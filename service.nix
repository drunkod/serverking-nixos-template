{ ... }:
{
  # This repository is a template. Replace this import with your own NixOS
  # service module, or edit examples/hello-nginx.nix directly.
  imports = [
    ./examples/hello-nginx.nix
  ];
}
