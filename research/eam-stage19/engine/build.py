from pathlib import Path

base = Path(__file__).resolve().parent
template = (base / 'page.html').read_text()
for marker, path in {
    '/* EAM18 */': base / '../../eam-stage18/audit.js',
    '/* EAM19 */': base / 'model.js',
    '/* STAGES */': base / '../operations/completion-stage19.json',
}.items():
    text = path.read_text()
    assert '</script' not in text.lower()
    template = template.replace(marker, text)
(base.parent / 'EAM-19-Review-Center.html').write_text(template)
