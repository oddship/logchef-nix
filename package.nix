{
  lib,
  stdenvNoCC,
  fetchurl,
  binutils,
}:

let
  release = lib.importJSON ./release.json;
  arches = {
    x86_64-linux = "amd64";
    aarch64-linux = "arm64";
  };
  arch = arches.${stdenvNoCC.hostPlatform.system};
in
stdenvNoCC.mkDerivation (finalAttrs: {
  pname = "logchef";
  inherit (release) version;

  src = fetchurl {
    url = "https://github.com/mr-karan/logchef/releases/download/v${finalAttrs.version}/logchef_${finalAttrs.version}_linux_${arch}.tar.gz";
    sha256 = release.hashes.${arch};
  };

  sourceRoot = ".";
  dontConfigure = true;
  dontBuild = true;
  dontStrip = true;
  dontPatchELF = true;

  installPhase = ''
    runHook preInstall
    install -Dm755 logchef "$out/bin/logchef"
    install -Dm644 LICENSE "$out/share/licenses/logchef/LICENSE"
    runHook postInstall
  '';

  nativeInstallCheckInputs = [ binutils ];
  doInstallCheck = true;
  installCheckPhase = ''
    runHook preInstallCheck
    # Verify the installed artifact is native and has no ELF interpreter.
    LC_ALL=C readelf -h "$out/bin/logchef" | grep -F ${
      lib.escapeShellArg (if arch == "amd64" then "Advanced Micro Devices X86-64" else "AArch64")
    }
    if readelf -l "$out/bin/logchef" | grep -F INTERP; then
      echo "Unexpected dynamic ELF interpreter" >&2
      exit 1
    fi
    "$out/bin/logchef" --help 2>&1 | grep -q -- "-config"
    cmp logchef "$out/bin/logchef"
    runHook postInstallCheck
  '';

  passthru.updateScript = ./update.sh;

  meta = {
    description = "Self-hosted log analytics and log explorer for ClickHouse and VictoriaLogs";
    homepage = "https://github.com/mr-karan/logchef";
    changelog = "https://github.com/mr-karan/logchef/releases/tag/v${finalAttrs.version}";
    license = lib.licenses.agpl3Only;
    mainProgram = "logchef";
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
    platforms = [
      "x86_64-linux"
      "aarch64-linux"
    ];
  };
})
