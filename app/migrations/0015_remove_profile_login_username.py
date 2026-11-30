from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("app", "0014_web_account_identity")]
    operations = [
        migrations.RemoveField(model_name="profileuser", name="login_username_key"),
        migrations.RemoveField(model_name="profileuser", name="login_username"),
    ]
