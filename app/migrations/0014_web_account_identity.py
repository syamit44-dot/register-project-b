from django.db import migrations, transaction


def move_profile_names(apps, schema_editor):
    db = schema_editor.connection.alias
    users = apps.get_model("auth", "User").objects.using(db)
    profiles = apps.get_model("app", "ProfileUser").objects.using(db)
    with transaction.atomic(using=db):
        for profile in profiles.select_related("username").iterator():
            user = profile.username
            changes = {}
            if not user.email and "@" in user.username:
                changes["email"] = user.username
            if profile.login_username and profile.login_username != user.username:
                changes["username"] = profile.login_username
            if changes:
                users.filter(pk=user.pk).update(**changes)


def enforce_unique_identifiers(apps, schema_editor):
    # Native Django admins can omit email. Only nonempty addresses are unique.
    if schema_editor.connection.vendor == "mysql":
        schema_editor.execute("""
            ALTER TABLE auth_user
            ADD COLUMN web_username_key VARCHAR(150) AS (LOWER(username)) VIRTUAL,
            ADD COLUMN web_email_key VARCHAR(254) AS (NULLIF(LOWER(email), '')) VIRTUAL,
            ADD UNIQUE INDEX web_username_ci (web_username_key),
            ADD UNIQUE INDEX web_email_ci (web_email_key)
        """)
    else:
        schema_editor.execute("CREATE UNIQUE INDEX web_username_ci ON auth_user (LOWER(username))")
        schema_editor.execute("CREATE UNIQUE INDEX web_email_ci ON auth_user (LOWER(email)) WHERE email <> ''")


class Migration(migrations.Migration):
    atomic = False
    dependencies = [
        ("app", "0013_product_families"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]
    operations = [
        migrations.RunPython(move_profile_names),
        migrations.RunPython(enforce_unique_identifiers),
    ]
