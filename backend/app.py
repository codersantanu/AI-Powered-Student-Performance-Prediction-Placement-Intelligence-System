import click
from pathlib import Path
from dotenv import load_dotenv
from . import create_app
from .assessment_bank_seed import seed_assessment_banks
from .extensions import db
from .models import User

load_dotenv(Path(__file__).with_name('.env'))
app = create_app()


@app.cli.command('create-admin')
@click.option('--name', prompt=True)
@click.option('--email', prompt=True)
@click.option('--password', prompt=True, hide_input=True, confirmation_prompt=True)
def create_admin(name, email, password):
    """Provision an admin through a trusted terminal, never public registration."""
    if not name.strip() or len(password) < 12 or len(password) > 128:
        raise click.BadParameter('Enter a name and a password of 12–128 characters.')
    email = email.strip().lower()
    if db.session.scalar(db.select(User).filter_by(email=email)):
        raise click.UsageError('An account with this email already exists.')
    user = User(name=name.strip(), email=email, role='admin')
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    print(f'Administrator provisioned: {email}')


@app.cli.command('import-assessment-banks')
def import_assessment_banks():
    """Import missing assessment content from the preserved source SQL files."""
    imported = seed_assessment_banks(db.session)
    db.session.commit()
    if not imported:
        click.echo('Assessment banks are already present; existing content and attempts were left unchanged.')
        return
    for bank in imported:
        click.echo(
            f"Imported {bank['kind']}: {bank['questions']} questions, "
            f"{bank['options']} options."
        )


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=False)
