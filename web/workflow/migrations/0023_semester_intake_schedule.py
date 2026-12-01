from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("workflow", "0022_resis_remote_sync"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.AddField("semester", "automate_intake", models.BooleanField(default=False)),
        migrations.AddField("semester", "intake_paused", models.BooleanField(default=False)),
        migrations.AddField(
            "semester",
            "intake_scheduled_by",
            models.ForeignKey(
                to=settings.AUTH_USER_MODEL,
                null=True,
                blank=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="scheduled_intakes",
            ),
        ),
    ]
