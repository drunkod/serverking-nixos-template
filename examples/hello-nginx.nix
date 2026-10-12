{ pkgs, ... }:
let
  site = pkgs.writeTextDir "index.html" ''
    <!doctype html>
    <html>
      <head><meta charset="utf-8"><title>ServerKing NixOS Template</title></head>
      <body>
        <h1>It works.</h1>
        <p>This VM was provisioned through the ServerKing/Cozystack template.</p>
        <p>Edit <code>service.nix</code> and redeploy to replace this example.</p>
      </body>
    </html>
  '';
in
{
  services.nginx.enable = true;
  services.nginx.virtualHosts."default" = {
    default = true;
    root = site;
  };

  networking.firewall.allowedTCPPorts = [ 80 ];
}
