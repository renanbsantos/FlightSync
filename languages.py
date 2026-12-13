"""Interface strings and local language preference."""
import locale
import os
from pathlib import Path

LANGUAGES = {"Português (Brasil)": "pt", "English": "en"}
PREFERENCE = Path(os.environ.get("APPDATA") or Path.home()) / "FlightSync" / "language.txt"

EN = {
    "Sincronize os voos e abra as duas câmeras no DaVinci Resolve.": "Sync your flights and open both camera angles in DaVinci Resolve.",
    "Nenhum vídeo selecionado": "No videos selected",
    "Os vídeos ficam no computador. O cache local acelera as próximas análises.": "Videos stay on this computer. A local cache speeds up repeat analysis.",
    "Vídeos": "Videos",
    "Vídeos…": "Videos…",
    "Pasta…": "Folder…",
    "Pasta sem vídeos": "No videos in this folder",
    "1   Câmera do drone": "1   Action camera",
    "2   Segunda câmera": "2   Second camera",
    " 3   Projeto ": " 3   Project ",
    "Segunda câmera": "Second camera",
    "Formato": "Aspect ratio",
    "Empilhado": "Stacked",
    "Lado a lado": "Side by side",
    "Só sincronizar": "Sync only",
    "Todos": "All layouts",
    "2 faixas": "2 tracks",
    "4   Salvar em": "4   Save to",
    "Alterar…": "Change…",
    "Não foi possível concluir a análise.": "Analysis could not be completed.",
    "Preparando análise…": "Preparing analysis…",
    "Criar projetos": "Create projects",
    "Abrir resultado": "Open output folder",
    "Escolha arquivos diferentes para a câmera e os óculos.": "Choose different files for the two cameras.",
    "Nenhum áudio em comum confirmado. Use gravações com pelo menos 10 segundos de som compartilhado.": "No shared audio detected. Use recordings with at least 10 seconds of matching audio.",
    "Nenhum par confirmado. Use vídeos com pelo menos 45 segundos de cenas em comum.": "No matches confirmed. Use videos with at least 45 seconds of overlapping footage.",
    "Sem par confirmado:": "Unmatched files:",
    "Resumo.txt": "Summary.txt",
    "Voo": "Flight",
    "Idioma": "Language",
}


def translate(language, text):
    return EN.get(text, text) if language == "en" else text


def load_language(path=PREFERENCE):
    try:
        saved = path.read_text(encoding="utf8").strip()
        if saved in LANGUAGES.values():
            return saved
    except (OSError, UnicodeError):
        pass
    system = locale.getlocale()[0] or ""
    return "pt" if system.lower().startswith(("pt", "portuguese")) else "en"


def save_language(language, path=PREFERENCE):
    try:
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(language, encoding="utf8")
    except OSError:
        pass  # Language switching still works on read-only profiles.
