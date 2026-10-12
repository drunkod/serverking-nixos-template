# Service secrets

Do not commit plaintext application secrets to this repository.

The infrastructure template only stores the ServerKing API credential and the
CI SSH deployment key in GitHub Actions Secrets. Application-specific secrets
should use a dedicated mechanism such as sops-nix/age, Vault, or an explicit
service-specific GitHub Actions step that copies a protected file to the VM.

The default example service requires no application secrets.
