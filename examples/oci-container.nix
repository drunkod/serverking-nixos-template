{ ... }:
{
  virtualisation.oci-containers.backend = "podman";
  virtualisation.oci-containers.containers.example-web = {
    image = "docker.io/library/nginx:alpine";
    ports = [ "8080:80" ];
  };

  networking.firewall.allowedTCPPorts = [ 8080 ];
}
