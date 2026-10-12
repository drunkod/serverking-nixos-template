{ lib, ... }:
{
  imports = [
    ./common.nix
  ];

  fileSystems."/" = {
    device = "/dev/disk/by-label/nixos";
    fsType = "ext4";
    autoResize = true;
  };

  fileSystems."/boot" = {
    device = "/dev/disk/by-label/ESP";
    fsType = "vfat";
  };

  boot.growPartition = true;
  boot.kernelParams = [ "console=ttyS0" ];

  boot.loader.systemd-boot.enable = true;
  boot.loader.grub.device = "/dev/vda";
  boot.loader.efi.canTouchEfiVariables = false;
  boot.loader.timeout = 0;

  services.cloud-init = {
    enable = true;
    network.enable = false;
  };

  networking.hostName = lib.mkDefault "nixos";
}
