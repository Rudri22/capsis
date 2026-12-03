from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("workflow", "0021_googleintakeconnection_public_url")]
    operations = [
        migrations.AddField(
            "resisconnection", "last_seen", models.DateTimeField(null=True, blank=True)
        ),
        migrations.AddField("resisconnection", "resis_open", models.BooleanField(default=False)),
        migrations.AddField(
            "resisconnection", "sync_requested", models.BooleanField(default=False)
        ),
        migrations.AddField(
            "resisconnection", "last_error", models.CharField(max_length=250, blank=True)
        ),
    ]
