# ServerKing NixOS Service Template

A reusable GitHub Template Repository for deploying arbitrary NixOS services to
a ServerKing/Cozystack tenant.

This repository is the generic infrastructure extracted from the working
`drunkod/nixos-serverking-vm` implementation. It intentionally contains no
VPN-specific deployment logic.

## What it does

One repository represents one service/application. The same repository can:

1. build a reusable 10 GiB NixOS EFI qcow2 golden image;
2. authenticate to the ServerKing Kubernetes/Cozystack API with a tenant
   service account;
3. create or reuse a `VMDisk`;
4. create or reuse a `VMInstance`;
5. wait for the real KubeVirt guest to reach `Running`;
6. obtain the public load-balancer IP;
7. deploy the exact Git commit to the VM over a dedicated CI SSH key;
8. run `nixos-rebuild switch`;
9. verify a selected public TCP port;
10. optionally publish an HTTP/WebSocket backend through the managed Cozystack
    `HTTPCache` HTTPS endpoint.

The deployment workflow is idempotent: running it again against the same VM
updates the NixOS service from the new repository commit instead of requiring a
new VM.

## Architecture

```text
GitHub repository created from this template
        |
        | service.nix + source code
        v
GitHub Actions: Deploy service
        |
        +--> ServerKing tenant API
        |      |
        |      +--> VMDisk
        |      +--> VMInstance
        |      +--> LoadBalancer Service
        |
        +--> SSH deployment key
               |
               v
        NixOS VM
          /opt/serverking-service/releases/<git-sha>
               |
               v
        nixos-rebuild switch
               |
               v
        your service

Optional HTTP path:

VM Service ClusterIP:<port>
        |
        v
Cozystack HTTPCache
        |
        v
https://<endpoint>.eu-host.serverking.cloud/
```

## Repository layout

```text
.
├── flake.nix
├── service.nix                  # edit this for your application
├── instance.nix.example         # instance.nix is generated during deployment
├── infra/
│   ├── common.nix
│   ├── runtime.nix
│   └── image.nix
├── examples/
│   ├── hello-nginx.nix
│   └── oci-container.nix
├── scripts/
│   ├── setup-github
│   ├── write-ci-kubeconfig
│   ├── serverking-auth-check
│   ├── import-base-disk
│   ├── provision-vm
│   ├── deploy-service
│   └── publish-http
└── .github/workflows/
    ├── validate.yml
    ├── check-serverking-api.yml
    ├── build-image.yml
    ├── import-base-disk.yml
    ├── deploy-service.yml
    └── publish-http.yml
```

## Quick start

### 1. Create a repository from this template

Use **Use this template** on GitHub and create a repository for the service,
for example:

```text
drunkod/my-web-service
```

Clone it to your MacBook and run:

```bash
./scripts/setup-github
```

That command creates a dedicated Ed25519 deployment key for this repository,
stores its private half as the GitHub Actions secret
`SERVER_SSH_PRIVATE_KEY`, and configures the non-secret repository variables.

### 2. Add the two ServerKing API secrets

The tenant credential is deliberately not copied between repositories.

Set:

```text
SERVERKING_TOKEN
SERVERKING_CA_B64
```

For example, after copying the service-account token from ServerKing:

```bash
pbpaste | gh secret set SERVERKING_TOKEN
```

After copying the kubeconfig `certificate-authority-data` value:

```bash
pbpaste | tr -d '\r\n[:space:]' | gh secret set SERVERKING_CA_B64
```

Then run the **Check ServerKing API** workflow.

### 3. Define your service

The default `service.nix` imports a small nginx example.

Replace it with any normal NixOS module. For example:

```nix
{ pkgs, ... }:
{
  environment.systemPackages = [ pkgs.git ];

  services.nginx.enable = true;
  services.nginx.virtualHosts."default" = {
    default = true;
    locations."/".return = "200 'hello from my service\n'";
  };

  networking.firewall.allowedTCPPorts = [ 80 ];
}
```

You can also use NixOS OCI containers; see
`examples/oci-container.nix`.

### 4. Deploy

Run the **Deploy service** workflow.

Default inputs are:

```text
name:           hello-service
instance type:  u1.small
disk:           20Gi
golden VMDisk:  nixos-26-05-v1
public ports:   22,80
health port:    80
```

The first run provisions the VM and deploys the repository. Later runs reuse
the same VM and switch it to the new Git commit.

## GitHub configuration

`scripts/setup-github` configures these repository variables:

```text
SERVERKING_NAMESPACE
SERVERKING_STORAGE_CLASS
SERVERKING_BASE_DISK
SERVERKING_API_SERVER
SERVER_SSH_PUBLIC_KEY
SERVERKING_SSH_PUBLIC_KEY   # when the local admin public key exists
```

Required GitHub Actions secrets:

```text
SERVERKING_TOKEN
SERVERKING_CA_B64
SERVER_SSH_PRIVATE_KEY
```

The ServerKing API credential is tenant-scoped. The deployment SSH key is
generated per service repository and is unrelated to your personal admin key.

## Why the disk source defaults to HTTP import

ServerKing currently uses `WaitForFirstConsumer` storage. A Cozystack
`VMDisk` application object can report ready before its backing PVC has been
materialized. CDI PVC-to-PVC cloning can then fail with:

```text
source/target size info missing
```

The provisioning script therefore uses `DISK_SOURCE_MODE=auto`:

- if the golden VMDisk has `spec.source.http.url`, new roots import that
  exact qcow2 URL;
- otherwise it falls back to `source.disk.name` cloning.

With `WaitForFirstConsumer`, provisioning creates or validates the root
`VMDisk`, then creates or validates the `VMInstance` that references it
**before waiting for either resource to become Ready**. If an import is slow
or a run is interrupted, rerun with the same name and settings. The script
reuses matching resources and reports mismatches or API errors without
overwriting or deleting them. To test this sequence without cloud resources,
run `python3 -m unittest discover -s tests -v`.

The guest uses `boot.growPartition = true` and ext4 `autoResize`, so the
10 GiB image automatically grows to a 20/50/100 GiB root disk.

## Golden image

The template contains the same image factory that was proven on the live
ServerKing tenant:

```bash
nix build .#serverking-image
```

The image is:

- NixOS 26.05, x86_64;
- GPT/EFI;
- qcow2;
- 10 GiB virtual size;
- QEMU guest profile;
- DHCP via systemd-networkd;
- OpenSSH;
- cloud-init;
- serial console;
- automatic root partition/filesystem growth.

The **Build NixOS golden image** workflow validates it with `qemu-img check`.
A tag such as `image-v26.05-2` also publishes the qcow2 as a GitHub Release.

Use **Import base disk** when you want to import a release/image URL into
Cozystack.

For normal service repositories you can simply reuse the already-existing
`nixos-26-05-v1` base disk.

## Managed HTTPS / WebSocket publishing

For an HTTP/WebSocket service, first deploy the VM, then run
**Publish managed HTTPS endpoint**.

Example:

```text
VM name:       my-web
backend port:  8080
endpoint name: my-web
```

The workflow creates a Cozystack `HTTPCache` pointing at the VM's internal
Service ClusterIP and exposes the provider-managed endpoint:

```text
https://my-web.eu-host.serverking.cloud/
```

This is optional. Arbitrary TCP services can continue to use VM
`externalPorts` directly.

## Updating a service

Commit your NixOS/application changes and run **Deploy service** again with the
same VM name.

The runner uploads the exact repository snapshot to:

```text
/opt/serverking-service/releases/<git-sha>
```

It evaluates the configuration first, then runs:

```text
nixos-rebuild switch --flake path:<release>#server
```

Only after a successful switch does it update:

```text
/opt/serverking-service/current
```

The VM keeps the five newest deployment snapshots.

### SSH host identity

Each VM generates its own SSH host keys at first boot and keeps them under
`/etc/ssh` on its persistent root disk. The NixOS configuration and default
provisioning cloud-config both set `ssh_deletekeys: false`, so cloud-init
preserves existing keys if its SSH module runs again. Do not copy private host
keys into the golden image. A custom `CLOUD_INIT_FILE` should also set
`ssh_deletekeys: false` and must not supply replacement `ssh_keys` or
remove the existing files.

Replacing the root disk does not preserve the old identity. If SSH reports a
changed fingerprint, verify it through a trusted channel rather than clearing
`known_hosts`.

For a fresh VM, pin the first verified host key, deploy a service, and reboot.
After each step, reconnect with `StrictHostKeyChecking=yes` and confirm the
same Ed25519 fingerprint.

## Application secrets

Do not put plaintext service secrets in `service.nix` or Git.

For real applications, add a secrets mechanism appropriate to that service,
for example sops-nix/age or a dedicated GitHub Actions deployment step. See
`secrets/README.md`.

## Safety

The repository does not contain a delete/destroy workflow. Provisioning can
create paid ServerKing resources, so creation is an explicit manual
`workflow_dispatch` action.

Managed HTTPS publishing also creates provider resources and is a separate
manual workflow.

## Proven building blocks

This template is based on the implementation already validated against the
live ServerKing tenant:

- Cozystack `apps.cozystack.io/v1alpha1` `VMDisk` and `VMInstance`;
- KubeVirt guest readiness;
- ServerKing service-account authentication from GitHub Actions;
- `replicated2` storage;
- `linux.efi` instance profile;
- NixOS qcow2 generated with nixpkgs `make-disk-image.nix`;
- provider load-balancer IP discovery;
- direct TCP publishing;
- optional Cozystack `HTTPCache` managed HTTPS.

The template keeps the infrastructure generic; the project-specific layer is
just normal NixOS code.
