{ config, lib, pkgs, modulesPath, ... }:
{
  imports = [
    ./runtime.nix
  ];

  system.build.serverkingImage = import "${modulesPath}/../lib/make-disk-image.nix" {
    inherit config lib pkgs;
    diskSize = 10240;
    bootSize = "512M";
    format = "qcow2";
    partitionTableType = "efi";
    copyChannel = false;
    name = "nixos-serverking-image";
    baseName = "nixos-serverking";
  };
}
