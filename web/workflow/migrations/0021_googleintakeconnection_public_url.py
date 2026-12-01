from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("workflow", "0020_section_major_restrictions")]
    operations = [
        migrations.AddField(
            model_name="googleintakeconnection",
            name="public_url",
            field=models.URLField(blank=True, max_length=600),
        ),
    ]
