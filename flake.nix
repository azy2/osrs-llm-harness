{
  description = "OSRS math + wiki tools dev shell";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    flake-utils.url = "github:numtide/flake-utils";
  };

  outputs = { self, nixpkgs, flake-utils }:
    flake-utils.lib.eachDefaultSystem (system:
      let
        pkgs = nixpkgs.legacyPackages.${system};
      in
      {
        devShells.default = pkgs.mkShell {
          name = "osrs-devshell";

          packages = with pkgs; [
            python3
            python3Packages.numpy
            python3Packages.scipy
            python3Packages.pytest
            nodejs_22 # runs the DPS-calc sidecar (dps_calc/sidecar.bundle.mjs)
            esbuild   # rebuilds the sidecar bundle (dps_calc/build.sh)
            yarn      # vendor/osrs-dps-calc dependency installs
            libsecret # secret-tool — OS credential store for GIM creds (osrs_math/credstore.py)
          ];

          shellHook = ''
            echo "🚀 OSRS dev shell ready (python + numpy + scipy + pytest + node)"
          '';
        };
      });
}
