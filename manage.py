"""Administrator tasks; run on the server, never exposed as web endpoints."""
import argparse
import getpass
from pathlib import Path
import sqlite3
from application import create_app, set_instructor
from records import import_records


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', help='Override SQLITE_PATH for a local database only.')
    commands = parser.add_subparsers(dest='command', required=True)
    credentials = commands.add_parser('set-instructor', help='Create or replace the instructor login; revokes existing sessions.')
    credentials.add_argument('--username', default='instructor')
    migration = commands.add_parser('import-records', help='Import existing quiz attempts without overwriting records.')
    migration.add_argument('source')
    args = parser.parse_args()
    app = create_app({'DATABASE': args.database} if args.database else None)
    store = app.extensions['records']
    try:
        if args.command == 'set-instructor':
            password = getpass.getpass('New instructor password (at least 12 characters): ')
            if password != getpass.getpass('Confirm password: '):
                raise ValueError('Passwords did not match. No credentials changed.')
            set_instructor(store, args.username, password)
            print('Instructor login saved. Previous instructor sessions have been revoked.')
        else:
            print(f'Imported {import_records(store, args.source)} attempts. Existing records preserved.')
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.exit(1, str(error) + '\n')
