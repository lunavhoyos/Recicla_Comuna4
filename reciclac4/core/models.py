from django.db import models
from django.utils import timezone


class UserChangeLog(models.Model):
    usuario = models.ForeignKey('Usuario', on_delete=models.CASCADE, related_name='change_logs')
    quien = models.CharField(max_length=150)
    accion = models.CharField(max_length=50)   # e.g. 'crear','editar','suspender','restaurar'
    detalle = models.TextField(blank=True, null=True)
    fecha = models.DateTimeField(auto_now_add=True)


    class Meta:
        db_table = 'core_userchangelog'
class Usuario(models.Model):
    # Opciones para el campo estado
    ESTADO_CHOICES = [
    ("pendiente", "Pendiente de aprobación"),
    ("aprobado", "Aprobado"),
    ("rechazado", "Rechazado"),
    ("activo", "Activo"),
    ("suspendido", "Suspendido"),   # 🔥 AGREGAR ESTO
]

    
    ROL_CHOICES = [
        ("residente", "Residente"),
        ("organizador", "Organizador"),
        ("administrador", "Administrador"),
    ]

    id_usuario = models.AutoField(primary_key=True)  
    nombre = models.CharField(max_length=50)
    apellido = models.CharField(max_length=50)
    correo = models.CharField(max_length=100, unique=True)
    contrasena = models.CharField(max_length=255)
    fecha_nacimiento = models.DateField(null=True, blank=True)
    barrio = models.CharField(max_length=100, null=True, blank=True)
    


    rol = models.CharField(max_length=20, choices=ROL_CHOICES)

    # CAMBIO IMPORTANTE: Usar choices para el estado
    estado = models.CharField(
        max_length=20, 
        choices=ESTADO_CHOICES, 
        default="pendiente"
    )
    
    foto = models.ImageField(upload_to='fotos_perfil/', blank=True, null=True)

    fecha_registro = models.DateTimeField(auto_now_add=True)
    last_update = models.DateTimeField(auto_now=True)
    reset_token = models.CharField(max_length=128, blank=True, null=True)
    class Meta:
        managed = True
        db_table = 'usuarios'

    def __str__(self):
        return f"{self.nombre} {self.apellido} <{self.correo}>"
    
    def puede_acceder(self):
        """
        Verifica si el usuario puede iniciar sesión
        Residentes: estado 'activo'
        Organizadores/Administradores: estado 'aprobado'
        """
        if self.rol == "residente":
            return self.estado == "activo"
        else:
            return self.estado == "aprobado"
        
    @property
    def puntaje_total(self):
        return self.puntajes.aggregate(total=models.Sum('puntos'))['total'] or 0
    
class Jornada(models.Model):
    id_jornada = models.AutoField(primary_key=True)
    titulo = models.CharField(max_length=100, null=True, blank=True)
    descripcion = models.TextField(null=True, blank=True)
    fecha = models.DateField(null=True, blank=True)
    hora = models.TimeField(null=True, blank=True)
    direccion = models.CharField(max_length=200, null=True, blank=True)
    barrio = models.CharField(max_length=100, null=True, blank=True)
    tipo_material = models.CharField(max_length=100, null=True, blank=True)
    cupo_maximo = models.IntegerField(null=True, blank=True)
    estado = models.CharField(
        max_length=10,
        choices=[
            ('pendiente', 'Pendiente'),
            ('activa', 'Activa'),
            ('finalizada', 'Finalizada'),
            ('cancelada', 'Cancelada'),
        ],
        default='pendiente'
    )

    id_organizador = models.ForeignKey(
        Usuario,
        on_delete=models.SET_NULL,
        null=True,
        db_column='id_organizador'
    )

    last_update = models.DateTimeField(auto_now=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)  # sin default

    class Meta:
        db_table = 'jornada'   # 💥 CONEXIÓN DIRECTA A TU TABLA
        managed = True      # 🔥 IMPORTANTE: Django no crea la tabla

    def __str__(self):
        return self.titulo

    @property
    def inscripciones_count(self):
        """Retorna el número de inscripciones actuales en la jornada"""
        return self.inscripcion_set.count()

    @property
    def cupo_disponible(self):
        """Retorna el cupo disponible (cupo_maximo - inscripciones actuales)"""
        if self.cupo_maximo is None:
            return None
        return max(0, self.cupo_maximo - self.inscripciones_count)

    @property
    def esta_llena(self):
        """Retorna True si la jornada está llena (cupo en cero)"""
        if self.cupo_maximo is None:
            return False
        return self.cupo_disponible <= 0

    @property
    def porcentaje_ocupacion(self):
        """Retorna el porcentaje de ocupación de la jornada"""
        if self.cupo_maximo is None or self.cupo_maximo == 0:
            return 0
        return min(100, int((self.inscripciones_count / self.cupo_maximo) * 100))

class Inscripcion(models.Model):
    id_inscripcion = models.AutoField(primary_key=True)
    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, db_column='id_usuario')
    jornada = models.ForeignKey(Jornada, on_delete=models.CASCADE, db_column='jornada_id')
    fecha_inscripcion = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'core_inscripcion'
    
    @property
    def id(self):
        """Compatibilidad: retorna id_inscripcion como id"""
        return self.id_inscripcion


class ObservacionAsistencia(models.Model):
    """Modelo para registrar observaciones de asistencia a jornadas"""
    
    TIPO_OBSERVACION = [
        ('presente', 'Asistió'),
        ('llegada_tarde', 'Llegó tarde'),
        ('ausente_justificado', 'Ausente justificado'),
        ('ausente_sin_justificar', 'Ausente sin justificación'),
    ]
    
    PUNTOS_POR_TIPO = {
        'presente': 10,           # Points for attending
        'llegada_tarde': 5,       # Points for arriving late
        'ausente_justificado': 0,  # No points for excused absence
        'ausente_sin_justificar': -5,  # Negative points for unexcused absence
    }
    
    id = models.AutoField(primary_key=True)
    # Usamos IntegerField para evitar problemas de FK con MySQL
    inscripcion_id = models.IntegerField()
    usuario_id = models.IntegerField()
    jornada_id = models.IntegerField()
    tipo = models.CharField(max_length=30, choices=TIPO_OBSERVACION, default='presente')
    observacion = models.TextField(blank=True, null=True)
    fecha_registro = models.DateTimeField(auto_now_add=True)
    puntos_asignados = models.IntegerField(default=0)
    
    class Meta:
        db_table = 'core_observacion_asistencia'
        ordering = ['-fecha_registro']
    
    def __str__(self):
        return f"Observación {self.id} - {self.get_tipo_display()}"
    
    def puede_registrar(self):
        """
        Verifica si aún se puede registrar la observación.
        Solo está habilitado durante el evento o hasta 24 horas después.
        """
        from django.utils import timezone
        from datetime import timedelta
        
        try:
            jornada = Jornada.objects.get(id_jornada=self.jornada_id)
        except Jornada.DoesNotExist:
            return True
            
        if not jornada.fecha or not jornada.hora:
            return True  # Si no hay fecha/hora, permitir registro
        
        # Combinar fecha y hora de la jornada
        fecha_hora_jornada = timezone.make_aware(
            datetime.combine(jornada.fecha, jornada.hora)
        )
        
        # Permitir registro hasta 24 horas después de la jornada
        limite_registro = fecha_hora_jornada + timedelta(hours=24)
        
        return timezone.now() <= limite_registro
    
    def calcular_puntos(self):
        """Retorna los puntos según el tipo de observación"""
        return self.PUNTOS_POR_TIPO.get(self.tipo, 0)



class TemaForo(models.Model):
    id_tema = models.AutoField(primary_key=True)
    titulo = models.CharField(max_length=100, null=True, blank=True)
    contenido = models.TextField(null=True, blank=True)

    id_usuario = models.ForeignKey(
        'Usuario',               # ← evita circular import
        on_delete=models.CASCADE,
        db_column='id_usuario',
        null=True,
        blank=True
    )

    fecha_publicacion = models.DateTimeField(default=timezone.now)
    last_update = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'tema_foro'
        ordering = ['-fecha_publicacion']

    def __str__(self):
        return self.titulo if self.titulo else "Sin título"


class Puntaje(models.Model):
    id = models.BigAutoField(primary_key=True)
    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='puntajes')
    puntos = models.IntegerField(default=0)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'core_puntaje'
class Notificacion(models.Model):
    id_notificacion = models.AutoField(primary_key=True)
    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, db_column='id_usuario')
    tipo = models.CharField(max_length=50, null=True, blank=True)
    mensaje = models.TextField(null=True, blank=True)
    fecha_envio = models.DateTimeField(auto_now_add=True)
    last_update = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'notificacion'

    def __str__(self):
        return f"Notificación {self.id_notificacion} - {self.tipo}"


class Recompensa(models.Model):
    CATEGORIA_CHOICES = [
        ("Accesorios", "Accesorios"),
        ("Hogar", "Hogar"),
        ("Ropa", "Ropa"),
        ("Herramientas", "Herramientas"),
    ]

    id = models.BigAutoField(primary_key=True)
    nombre = models.CharField(max_length=100)
    descripcion = models.TextField(blank=True, null=True)
    puntos = models.IntegerField(default=0)
    categoria = models.CharField(max_length=20, choices=CATEGORIA_CHOICES)
    stock = models.IntegerField(default=0)
    activa = models.BooleanField(default=True)
    imagen_url = models.CharField(max_length=255, blank=True, null=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    last_update = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'core_recompensa'
        ordering = ['categoria', 'nombre']

    def __str__(self):
        return f"{self.nombre} ({self.puntos} pts)"


class CanjeRecompensa(models.Model):
    id = models.BigAutoField(primary_key=True)
    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='canjes')
    recompensa = models.ForeignKey(Recompensa, on_delete=models.CASCADE, related_name='canjes')
    puntos_utilizados = models.IntegerField(default=0)
    fecha_canje = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'core_canje_recompensa'
        ordering = ['-fecha_canje']

    def __str__(self):
        return f"{self.usuario.nombre} canjeó {self.recompensa.nombre}"

