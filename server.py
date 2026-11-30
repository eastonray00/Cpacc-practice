"""Local Flask launcher and backwards-compatible CSV export command."""
import argparse
from pathlib import Path
from records import *  # Preserve imports used by existing integrations/tests.

if __name__ == '__main__':
    from application import create_app
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--pass-percent', type=int, choices=[80], default=80)
    parser.add_argument('--database', type=Path)
    parser.add_argument('--export-csv', type=Path)
    args = parser.parse_args()
    settings = {'SESSION_COOKIE_SECURE': False}
    if args.database:
        settings['DATABASE'] = str(args.database)
    app = create_app(settings)
    if args.export_csv:
        export_csv(app.extensions['records'], args.export_csv)
        print(f'Exported saved results to {args.export_csv}')
    else:
        print(f'Quiz: http://{args.host}:{args.port} - passing threshold 80%', flush=True)
        app.run(host=args.host, port=args.port, debug=False)
