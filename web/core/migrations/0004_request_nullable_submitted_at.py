from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0003_export_log")]

    operations = [
        migrations.AlterField(
            model_name="request",
            name="submitted_at",
            field=models.DateTimeField(null=True),
        ),
    ]
