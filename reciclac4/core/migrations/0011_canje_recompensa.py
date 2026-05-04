from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0010_recompensa'),
    ]

    operations = [
        migrations.CreateModel(
            name='CanjeRecompensa',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('puntos_utilizados', models.IntegerField(default=0)),
                ('fecha_canje', models.DateTimeField(auto_now_add=True)),
                ('recompensa', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='canjes', to='core.recompensa')),
                ('usuario', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='canjes', to='core.usuario')),
            ],
            options={
                'db_table': 'core_canje_recompensa',
                'ordering': ['-fecha_canje'],
            },
        ),
    ]