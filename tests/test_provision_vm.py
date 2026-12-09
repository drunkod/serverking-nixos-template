"""Run the actual provision-vm entry point without talking to a cluster."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "provision-vm"
IMAGE = "https://example.invalid/nixos.qcow2"
MOCK = r'''#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys

p = Path(os.environ["MOCK_STATE"])
st = json.loads(p.read_text())
args = sys.argv[1:]
def save(event):
    st["events"].append(event)
    p.write_text(json.dumps(st))
def fail(message):
    print(message, file=sys.stderr)
    sys.exit(1)

if args[0] == "create":
    obj = json.load(sys.stdin)
    kind = obj["kind"]
    if kind in st["objects"]:
        fail("duplicate create")
    if kind == "VMInstance":
        name = obj["spec"]["disks"][0]["name"]
        if st["objects"]["VMDisk"]["metadata"]["name"] != name:
            fail("wrong VM disk reference")
    st["objects"][kind] = obj
    save("create:" + kind)
elif args[0] == "wait":
    item = args[2]
    if "VMDisk" not in st["objects"] or "VMInstance" not in st["objects"]:
        fail("WaitForFirstConsumer: VM must reference disk before any wait")
    kind = "disk" if item.startswith("vmdisk.") else "vm" if item.startswith("vminstance.") else "kubevirt"
    save("wait:" + kind)
    if st.get("timeout") == kind:
        fail("timed out waiting for " + kind)
elif args[0] == "get":
    item = args[1]
    if item.endswith("/base"):
        print(json.dumps({"spec": {"source": {"http": {"url": "https://example.invalid/nixos.qcow2"}}}}))
    elif item.startswith(("vmdisk.", "vminstance.")) and "/" in item and not item.endswith("/base"):
        if any(x.startswith("custom-columns=") for x in args):
            print("ready")
            sys.exit(0)
        kind = "VMDisk" if item.startswith("vmdisk.") else "VMInstance"
        if st.get("forbidden") == kind:
            fail("403 Forbidden")
        if kind in st["objects"]:
            print(json.dumps(st["objects"][kind]))
        elif "--ignore-not-found" not in args:
            fail("NotFound")
    elif item == "services" or item == "svc":
        print('{"items":[]}')
    elif any(x.startswith("jsonpath=") for x in args):
        print("Running", end="")
    else:
        print("ready")
else:
    fail("unexpected kubectl call: " + repr(args))
'''

class Provisioning(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        mock = self.root / "kubectl"
        mock.write_text(MOCK)
        mock.chmod(0o755)
        self.state = self.root / "state.json"

    def run_provision(self, objects=None, **extra):
        self.state.write_text(json.dumps({"objects": objects or {}, "events": [], **extra}))
        env = {
            "PATH": f"{self.root}{os.pathsep}{os.environ['PATH']}",
            "MOCK_STATE": str(self.state),
            "SSH_PUBLIC_KEYS": "ssh-ed25519 TEST_ONLY",
            "WAIT_TIMEOUT": "1s",
        }
        run = subprocess.run(
            ["bash", str(SCRIPT), "smoke", "u1.small", "20Gi", "base"],
            env=env, capture_output=True, text=True, timeout=15,
        )
        return run, json.loads(self.state.read_text())

    def ok(self, run):
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_create_both_before_wait(self):
        run, st = self.run_provision()
        self.ok(run)
        self.assertEqual(st["events"], [
            "create:VMDisk", "create:VMInstance", "wait:disk", "wait:vm", "wait:kubevirt",
        ])
        self.assertIn("ssh_deletekeys: false", st["objects"]["VMInstance"]["spec"]["cloudInit"])

    def test_resume_from_existing_disk(self):
        _, old = self.run_provision()
        run, st = self.run_provision({"VMDisk": old["objects"]["VMDisk"]})
        self.ok(run)
        self.assertEqual(st["events"], ["create:VMInstance", "wait:disk", "wait:vm", "wait:kubevirt"])

    def test_reuse_existing_objects(self):
        _, old = self.run_provision()
        run, st = self.run_provision(old["objects"])
        self.ok(run)
        self.assertEqual(st["events"], ["wait:disk", "wait:vm", "wait:kubevirt"])
        self.assertEqual(st["objects"], old["objects"])

    def test_refuse_mismatched_existing_disk(self):
        _, old = self.run_provision()
        old["objects"]["VMDisk"]["spec"]["storage"] = "50Gi"
        run, st = self.run_provision(old["objects"])
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("different specification", run.stderr)
        self.assertEqual(st["events"], [])

    def test_refuse_mismatched_existing_vm(self):
        _, old = self.run_provision()
        old["objects"]["VMInstance"]["spec"]["instanceType"] = "wrong"
        run, st = self.run_provision(old["objects"])
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("different specification", run.stderr)
        self.assertEqual(st["events"], [])

    def test_forbidden_is_not_absent(self):
        run, st = self.run_provision(forbidden="VMDisk")
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("403 Forbidden", run.stderr)
        self.assertEqual(st["events"], [])

    def test_timeout_keeps_objects_for_retry(self):
        run, st = self.run_provision(timeout="disk")
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(st["events"], ["create:VMDisk", "create:VMInstance", "wait:disk"])
        retry, final = self.run_provision(st["objects"])
        self.ok(retry)
        self.assertEqual(final["events"], ["wait:disk", "wait:vm", "wait:kubevirt"])
