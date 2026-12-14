# The tools which are not Python: uv and uv.lock hold the others. Same versions here and in the CI: nixpkgs is pinned.
{
  pkgs ? import (fetchTarball {
    # nixos-26.05
    url = "https://github.com/NixOS/nixpkgs/archive/9aa1957a97793db1ac0df0b9f6a9d1da286a24f9.tar.gz";
    sha256 = "0ylixxka8if69x4q3iyx35dmvxlvi8hfwmkv4mk8mcl43z3vjmlz";
  }) { },
}:
pkgs.mkShellNoCC {
  packages = [
    # Their commands only: djlint is a Python application, its libraries must not shadow those of the venv
    (pkgs.buildEnv {
      name = "yourss-tools";
      paths = [
        pkgs.oxlint # JavaScript, .oxlintrc.json
        pkgs.djlint # Jinja templates, [tool.djlint] of pyproject.toml
        pkgs.yq-go # the chart version, `just release`
      ];
      pathsToLink = [ "/bin" ];
    })
  ];
  # The date of every file of a wheel built in this shell
  shellHook = "unset SOURCE_DATE_EPOCH";
}
