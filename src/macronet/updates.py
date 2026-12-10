"""Selección de versiones estables de Windows, independiente de la interfaz."""

import re
from dataclasses import dataclass

REPOSITORY = "https://github.com/VanLinux/macronet-transport"
RELEASES_API = "https://api.github.com/repos/VanLinux/macronet-transport/releases"
_VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


def version_key(version: str) -> tuple[int, int, int]:
    match = _VERSION.fullmatch(version)
    if match is None:
        raise ValueError("Número de versión no válido.")
    return tuple(int(part) for part in match.groups())


@dataclass(frozen=True)
class WindowsRelease:
    version: str

    @property
    def url(self) -> str:
        return f"{REPOSITORY}/releases/tag/windows-v{self.version}"


def latest_windows_release(releases: list) -> WindowsRelease | None:
    """Selecciona únicamente publicaciones estables con un instalador completo."""
    if not isinstance(releases, list):
        raise ValueError("Respuesta de GitHub no válida.")
    available = []
    for release in releases:
        if not isinstance(release, dict):
            raise ValueError("Publicación no válida.")
        tag = release.get("tag_name")
        if not isinstance(tag, str):
            raise ValueError("Etiqueta de publicación no válida.")
        if not tag.startswith("windows-v") or not _VERSION.fullmatch(tag[9:]):
            continue
        if not isinstance(release.get("draft"), bool) or not isinstance(
            release.get("prerelease"), bool
        ):
            raise ValueError("Estado de publicación no válido.")
        if release["draft"] or release["prerelease"]:
            continue
        version = tag[9:]
        filename = f"MacroNet-Transport-{version}-Windows-x64-Setup.exe"
        assets = release.get("assets")
        if not isinstance(assets, list):
            raise ValueError("Archivos de publicación no válidos.")
        expected_url = f"{REPOSITORY}/releases/download/{tag}/{filename}"
        if any(
            isinstance(asset, dict)
            and asset.get("name") == filename
            and asset.get("state") == "uploaded"
            and type(asset.get("size")) is int
            and asset["size"] > 0
            and asset.get("browser_download_url") == expected_url
            for asset in assets
        ):
            available.append(WindowsRelease(version))
    return max(available, key=lambda item: version_key(item.version), default=None)
