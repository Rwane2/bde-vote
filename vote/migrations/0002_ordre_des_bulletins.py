"""Secret du vote : supprime l'ordre d'arrivée des bulletins dans SQLite.

SQLite numérote en cachette les lignes d'une table (« rowid ») dans l'ordre d'insertion. En rapprochant
cet ordre de l'heure de connexion des électeurs, on pourrait deviner des votes. Une table
« WITHOUT ROWID » est rangée selon son identifiant aléatoire : l'ordre d'arrivée n'existe plus.
"""
from django.db import migrations


def _reconstruire(schema_editor, suffixe):
    if schema_editor.connection.vendor != "sqlite":
        return
    with schema_editor.connection.cursor() as c:
        c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='vote_bulletin'")
        sql = c.fetchone()[0]
        if sql.upper().endswith("WITHOUT ROWID"):
            sql = sql[:-len("WITHOUT ROWID")].rstrip()
        c.execute("SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name='vote_bulletin' AND sql IS NOT NULL")
        index = [ligne[0] for ligne in c.fetchall()]
        c.execute(sql.replace('"vote_bulletin"', '"vote_bulletin_neuf"', 1) + suffixe)
        c.execute('INSERT INTO "vote_bulletin_neuf" SELECT * FROM "vote_bulletin" ORDER BY "id"')
        c.execute('DROP TABLE "vote_bulletin"')
        c.execute('ALTER TABLE "vote_bulletin_neuf" RENAME TO "vote_bulletin"')
        for requete in index:
            c.execute(requete)


def sans_ordre(apps, schema_editor):
    _reconstruire(schema_editor, " WITHOUT ROWID")


def retour(apps, schema_editor):
    _reconstruire(schema_editor, "")


class Migration(migrations.Migration):
    dependencies = [("vote", "0001_initial")]
    operations = [migrations.RunPython(sans_ordre, retour)]
