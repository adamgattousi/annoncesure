"""Validation d'une image par son CONTENU réel (octets magiques), pas par son nom ni son Content-Type."""
import struct

PNG = b"\x89PNG\r\n\x1a\n"
JPEG = b"\xff\xd8\xff"


def type_reel(donnees: bytes) -> str | None:
    if donnees.startswith(PNG):
        return "image/png"
    if donnees.startswith(JPEG):
        return "image/jpeg"
    return None


def dimensions(donnees: bytes, mime: str) -> tuple[int | None, int | None]:
    try:
        if mime == "image/png":
            largeur, hauteur = struct.unpack(">II", donnees[16:24])
            return largeur, hauteur
        # JPEG : on parcourt les segments jusqu'au marqueur SOF
        i = 2
        while i + 9 < len(donnees):
            if donnees[i] != 0xFF:
                i += 1
                continue
            marqueur = donnees[i + 1]
            longueur = struct.unpack(">H", donnees[i + 2:i + 4])[0]
            if marqueur in (0xC0, 0xC1, 0xC2):
                hauteur, largeur = struct.unpack(">HH", donnees[i + 5:i + 9])
                return largeur, hauteur
            i += 2 + longueur
    except struct.error:
        pass
    return None, None
