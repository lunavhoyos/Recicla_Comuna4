from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0008_observacionasistencia_remove_denuncia_publicacion_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='Recompensa',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('nombre', models.CharField(max_length=100)),
                ('descripcion', models.TextField(blank=True, null=True)),
                ('puntos', models.IntegerField(default=0)),
                ('categoria', models.CharField(choices=[('Accesorios', 'Accesorios'), ('Hogar', 'Hogar'), ('Ropa', 'Ropa'), ('Herramientas', 'Herramientas')], max_length=20)),
                ('stock', models.IntegerField(default=0)),
                ('activa', models.BooleanField(default=True)),
                ('imagen_url', models.CharField(blank=True, max_length=255, null=True)),
                ('fecha_creacion', models.DateTimeField(auto_now_add=True)),
                ('last_update', models.DateTimeField(auto_now=True)),
            ],
            options={
                'db_table': 'core_recompensa',
                'ordering': ['categoria', 'nombre'],
            },
        ),
    ]