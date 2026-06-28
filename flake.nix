{
  description = "Antigravity IDE Multi-Account Profile Manager";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    utils.url = "github:numtide/flake-utils";
  };

  outputs = { self, nixpkgs, utils }:
    utils.lib.eachDefaultSystem (system:
      let
        pkgs = import nixpkgs { inherit system; };
      in
      {
        devShells.default = pkgs.mkShell {
          buildInputs = [ pkgs.python3 ];
        };
        packages.default = pkgs.writeShellApplication {
          name = "agy-ide-accounts";
          runtimeInputs = [ pkgs.python3 ];
          text = ''
            python3 ${./agy_ide_accounts.py} "$@"
          '';
        };
      }
    );
}
