# family

A server-rendered family tree app built with Django 5, Django templates, and SQLite by default. It records people and only two relationship types: parent/child and partner/spouse. Other family labels are intentionally not stored; they can be inferred from these underlying links later.

## Setup

Python 3.12 is recommended. From the project directory:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open <http://127.0.0.1:8000/> and register an account. To load the sample family into one of your trees, run `python manage.py seed_demo --username YOUR_USERNAME` after registering. The default database is `db.sqlite3`. Set `DATABASE_URL` to a `dj-database-url` compatible URL to use another database, for example PostgreSQL. Set `SECRET_KEY` and `DEBUG=false` when running outside local development.

For a larger synthetic dataset, run `python manage.py bake`. This creates 100 Faker-generated users (password `admin`) and generates 1–3 family trees with realistic people and family relationships for every user in the system, including accounts created before running the command. The dataset uses a fixed seed and can be recreated by running the command again.

The family pages require a logged-in Django user. Create an account at `/accounts/register/` or create an administrator with `python manage.py createsuperuser`. Each user owns separate family trees and can create multiple trees. Owners may share a tree with an existing account and choose **Can view** or **Can view and edit people and relationships**. Owners retain control of tree settings and sharing. People and relationships are isolated to their tree.

## URLs

| URL | Purpose |
| --- | --- |
| `/accounts/register/` | Create an account |
| `/accounts/login/` | Log in |
| `/` | Browse owned and shared family trees |
| `/trees/add/` | Create a family tree |
| `/trees/<id>/` | Browse people in a family tree |
| `/trees/<id>/view/` | Open the whole family tree around a person with recorded parents |
| `/trees/<id>/share/` | Share a tree with an account |
| `/trees/<id>/people/add/` | Add a person |
| `/trees/<id>/people/bulk-add/` | Add several people in one submission |
| `/trees/<id>/people/import/` | Import a person from another tree owned by the same user, optionally with their spouse, children, all descendant generations, and relationships |
| `/people/<id>/edit/` | Edit a person in a tree you own or can edit |
| `/people/<id>/delete/` | Delete a person in a tree you own or can edit |
| `/tree/<id>/` | View a tree centred on a person (`up` and `down` accept 0–9 by default); use **Show whole connected tree** to display every connected generation |
| `/tree/<id>/relationship/add/` | Add a parent/child or partnership link |
| `/relationships/parent-child/<id>/delete/` | Remove a parent/child link (POST) |
| `/relationships/partnership/<id>/delete/` | Remove a partnership (POST) |
| `/admin/` | Django admin |

## Data model

`Person` stores a name, optional gender, and optional birth date. `ParentChild` stores directed parent-to-child links, and `Partnership` stores a symmetric pair with a spouse/partner kind and optional dates. Model validation prevents invalid parentage, cycles, and invalid or duplicate active partnerships. Derived labels such as siblings and in-laws are not stored.

## Tests

Run the test suite with:

```powershell
python -m pytest
```
