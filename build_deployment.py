"""Create the upload package without private data or the original SQL sandbox."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parent
files = ['app.py', 'application.py', 'records.py', 'manage.py', 'requirements.txt',
         'CPACC_Quiz_Accessible-3.html', 'CPACC_Quiz.css', 'quiz.js', 'timer.js', 'DEPLOYMENT.md']
files += [str(path.relative_to(root)) for path in (root / 'templates').glob('*.html')]
target = root / 'dist' / 'cpacc-w3spaces.zip'
target.parent.mkdir(exist_ok=True)
with ZipFile(target, 'w', ZIP_DEFLATED) as archive:
    for file in files:
        archive.write(root / file, str(Path(file)).replace('\\', '/'))
print(f'Created {target}')
