"""Add pronouns and timezone metadata to persona model."""

from django.conf import settings
from django.db import migrations, models

import core.timezones


class Migration(migrations.Migration):
    dependencies = [
        ("personas", "0003_persona_image"),
    ]

    operations = [
        migrations.AddField(
            model_name="persona",
            name="pronouns",
            field=models.CharField(
                blank=True,
                help_text="Optional pronoun set such as she/her or they/them.",
                max_length=50,
                null=True,
                verbose_name="Pronouns",
            ),
        ),
        migrations.AddField(
            model_name="persona",
            name="timezone",
            field=models.CharField(
                choices=core.timezones.TIMEZONE_CHOICES,
                default=settings.TIME_ZONE,
                help_text="Primary timezone used for scheduling and availability.",
                max_length=64,
                verbose_name="Timezone",
            ),
            preserve_default=True,
        ),
    ]
