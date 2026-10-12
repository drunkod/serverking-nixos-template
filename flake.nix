{
  description = "Universal NixOS service template for ServerKing / Cozystack";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";
  };

  outputs = { nixpkgs, ... }:
    let
      system = "x86_64-linux";

      instanceModule =
        if builtins.pathExists ./instance.nix
        then [ ./instance.nix ]
        else [ ];

      serverSystem = nixpkgs.lib.nixosSystem {
        inherit system;
        modules = [
          ./infra/runtime.nix
          ./service.nix
        ] ++ instanceModule;
      };

      imageSystem = nixpkgs.lib.nixosSystem {
        inherit system;
        modules = [
          ./infra/image.nix
        ];
      };
    in
    {
      nixosConfigurations.server = serverSystem;
      nixosConfigurations.serverking-image = imageSystem;

      packages.${system} = {
        serverking-image = imageSystem.config.system.build.serverkingImage;
        default = imageSystem.config.system.build.serverkingImage;
      };
    };
}
