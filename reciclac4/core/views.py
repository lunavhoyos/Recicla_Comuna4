from django.http import HttpResponse
from django.shortcuts import render, redirect
from django.contrib import messages
from .models import Usuario, Recompensa, CanjeRecompensa
from .forms import JornadaForm
from django.shortcuts import get_object_or_404, render
from .models import Jornada, Inscripcion, ObservacionAsistencia
from .forms import InscripcionForm
from django.utils import timezone
from .models import Jornada, Usuario
from django.core.mail import send_mail
from django.urls import reverse
from django.contrib.sites.shortcuts import get_current_site
from .models import TemaForo, Usuario
from django.utils import timezone
from .models import Jornada
from datetime import datetime
from django.contrib.auth.hashers import check_password, make_password
from django.db.models import Sum
from django.contrib.auth.decorators import login_required

from functools import wraps
from .models import Notificacion
from django.db import models
from .decorators import rol_required
from django.db.models import Sum, Max
from .models import Usuario, Puntaje
from .forms import JornadaForm, AsignarPuntajeForm  # <-- Asegúrate de importar aquí
from .forms import PuntajeForm
import openpyxl
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Q
from xhtml2pdf import pisa
from django.template.loader import render_to_string
import io
from django.shortcuts import render, redirect, get_object_or_404
from django.core.paginator import Paginator
from django.http import JsonResponse, HttpResponse
from django.db.models import Q
from django.utils import timezone
from .models import Usuario, UserChangeLog
from .forms import UsuarioForm
from django.urls import reverse
from django.core.mail import send_mail
from django.utils.crypto import get_random_string
from .forms import PasswordResetRequestForm
from .models import Notificacion


# ---------------------------
# INICIO DE SESION Y REGISTRO
# ---------------------------

# LOGIN
def login_view(request):
    if request.method == "POST":
        correo = request.POST.get("correo")
        contrasena = request.POST.get("contrasena")

        try:
            usuario = Usuario.objects.get(correo=correo)

            # validar la contraseña encriptada
            if not check_password(contrasena, usuario.contrasena):
                messages.error(request, "Correo o contraseña incorrectos")
                return redirect("login")

            # Verificar estado
            if not usuario.puede_acceder():
                if usuario.estado == 'pendiente':
                    messages.error(request, "Tu cuenta está pendiente de aprobación.")
                elif usuario.estado == 'rechazado':
                    messages.error(request, "Tu solicitud fue rechazada.")
                return redirect("login")

        except Usuario.DoesNotExist:
            messages.error(request, "Correo o contraseña incorrectos")
            return redirect("login")

        # Normalizar rol y guardar sesión
        rol_normalizado = (usuario.rol or "").strip().lower()

        request.session["usuario_id"] = usuario.id_usuario
        request.session["usuario_nombre"] = usuario.nombre
        request.session["usuario_rol"] = rol_normalizado

        # Redirección por rol
        if rol_normalizado == "administrador":
            return redirect("admi_inicio")
        elif rol_normalizado == "organizador":
            return redirect("organizador_inicio")
        else:
            return redirect("residente_inicio")

    return render(request, "login/login.html")



# REGISTRO
def register_view(request):
    if request.method == "POST":
        nombre = request.POST.get("nombre")
        apellido = request.POST.get("apellido")
        correo = request.POST.get("correo")
        contrasena = request.POST.get("contrasena")
        fecha_nacimiento = request.POST.get("fecha_nacimiento")
        barrio = request.POST.get("barrio")
        rol = request.POST.get("rol")

        # Validar correo único
        if Usuario.objects.filter(correo=correo).exists():
            messages.error(request, "El correo ya está registrado.")
            return redirect("register")

        # NUEVA LÓGICA DE ESTADO
        if rol == "residente":
            estado_inicial = "activo"  # Residentes activos inmediatamente
            mensaje_exito = "🎉 Registro exitoso. Ya puedes iniciar sesión."
        else:
            estado_inicial = "pendiente"  # Organizadores/Administradores requieren aprobación
            mensaje_exito = "⏳ Registro exitoso. Tu cuenta está pendiente de aprobación. Recibirás un correo cuando sea revisada."

        nuevo_usuario = Usuario.objects.create(
            nombre=nombre,
            apellido=apellido,
            correo=correo,
            contrasena=make_password(contrasena),
            fecha_nacimiento=fecha_nacimiento,
            barrio=barrio,
            rol=rol,
            estado=estado_inicial
        )

        # Enviar correo de aprobación SOLO para organizadores y administradores
        if rol in ["organizador", "administrador"]:
            dominio = get_current_site(request).domain
            aprobar_url = f"http://{dominio}/aprobar/{nuevo_usuario.id_usuario}/"
            rechazar_url = f"http://{dominio}/rechazar/{nuevo_usuario.id_usuario}/"

            mensaje_admin = f"""
NUEVA SOLICITUD DE USUARIO QUE REQUIERE APROBACIÓN:

📋 Información del usuario:
• Nombre: {nombre} {apellido}
• Correo: {correo}
• Rol solicitado: {rol.upper()}
• Barrio: {barrio}
• Fecha de registro: {nuevo_usuario.fecha_registro}

⚡ Acciones disponibles:

✅ Aprobar usuario: {aprobar_url}
❌ Rechazar usuario: {rechazar_url}
"""

            send_mail(
                subject=f"🔔 Nueva solicitud de {rol} - Recicla Comuna 4",
                message=mensaje_admin,
                from_email="salohenao19@gmail.com",
                recipient_list=["salohenao19@gmail.com"],
                fail_silently=False,
            )

        messages.success(request, mensaje_exito)
        return redirect("login")

    return render(request, "login/register.html")
# views.py - AGREGA esta vista
def solicitudes_pendientes(request):
    """Vista para ver usuarios pendientes de aprobación"""
    if not request.session.get("usuario_id"):
        return redirect("login")
    
    # Solo administradores pueden ver esto
    usuario_actual = Usuario.objects.get(id_usuario=request.session["usuario_id"])
    if usuario_actual.rol != "administrador":
        messages.error(request, "No tienes permisos para ver esta página.")
        return redirect("admi_inicio")
    
    pendientes = Usuario.objects.filter(estado='pendiente')
    return render(request, "administrador/solicitudes_pendientes.html", {
        'solicitudes': pendientes
    })

def aprobar_usuario(request, id_usuario):
    usuario = Usuario.objects.get(id_usuario=id_usuario)
    
    if usuario.estado == 'pendiente':
        usuario.estado = 'aprobado'
        usuario.save()
        
        # Enviar correo de notificación al usuario
        send_mail(
            subject="✅ Tu cuenta ha sido aprobada - Recicla Comuna 4",
            message=f"""
¡Felicidades {usuario.nombre}!

Tu solicitud para el rol de {usuario.rol} ha sido aprobada.

Ahora puedes iniciar sesión en: http://{get_current_site(request).domain}

Saludos,
Equipo Recicla Comuna 4
            """,
            from_email="salohenao19@gmail.com",
            recipient_list=[usuario.correo],
            fail_silently=False,
        )
        
        return HttpResponse(f"""
        <div style="text-align: center; padding: 50px; font-family: Arial;">
            <h2 style="color: #27AE60;">✅ Usuario Aprobado</h2>
            <p>El usuario <strong>{usuario.nombre}</strong> ha sido aprobado exitosamente.</p>
            <p>Se ha enviado una notificación por correo.</p>
            <a href="/" style="color: #2e7d32;">Volver al inicio</a>
        </div>
        """)
    else:
        return HttpResponse("Este usuario ya fue procesado anteriormente.")

def rechazar_usuario(request, id_usuario):
    usuario = Usuario.objects.get(id_usuario=id_usuario)
    
    if usuario.estado == 'pendiente':
        usuario.estado = 'rechazado'
        usuario.save()
        
        # Enviar correo de notificación al usuario
        send_mail(
            subject="❌ Solicitud de cuenta rechazada - Recicla Comuna 4",
            message=f"""
Hola {usuario.nombre},

Lamentamos informarte que tu solicitud para el rol de {usuario.rol} ha sido rechazada.

Si crees que esto es un error, por favor contacta al administrador del sistema.

Saludos,
Equipo Recicla Comuna 4
            """,
            from_email="salohenao19@gmail.com",
            recipient_list=[usuario.correo],
            fail_silently=False,
        )
        
        return HttpResponse(f"""
        <div style="text-align: center; padding: 50px; font-family: Arial;">
            <h2 style="color: #e74c3c;">❌ Usuario Rechazado</h2>
            <p>El usuario <strong>{usuario.nombre}</strong> ha sido rechazado.</p>
            <p>Se ha enviado una notificación por correo.</p>
            <a href="/" style="color: #2e7d32;">Volver al inicio</a>
        </div>
        """)
    else:
        return HttpResponse("Este usuario ya fue procesado anteriormente.")



def password_reset_request(request):
    if request.method == "POST":
        form = PasswordResetRequestForm(request.POST)
        if form.is_valid():
            correo = form.cleaned_data['correo']
            try:
                usuario = Usuario.objects.get(correo=correo)
                token = get_random_string(64)
                usuario.reset_token = token
                usuario.save()

                print(f"TOKEN GUARDADO: {usuario.reset_token}")  # 👈 para verificar
                # Generar token temporal
                token = get_random_string(64)
                
                usuario.reset_token = token
                usuario.save()
                

                dominio = get_current_site(request).domain
                reset_url = f"http://{dominio}/reset_password/{token}/"

                mensaje = f"""
Hola {usuario.nombre},

Recibimos una solicitud para restablecer tu contraseña.

Haz clic en el siguiente enlace para crear una nueva contraseña:

{reset_url}

Si no solicitaste esto, puedes ignorar este mensaje.

Saludos,
Equipo Recicla Comuna 4
                """

                send_mail(
                    subject="🔑 Restablecer contraseña - RC4",
                    message=mensaje,
                    from_email="salohenao19@gmail.com",
                    recipient_list=[correo],
                    fail_silently=False,
                )

                messages.success(request, "Se ha enviado un enlace a tu correo para restablecer tu contraseña.")
                return redirect("login")

            except Usuario.DoesNotExist:
                messages.error(request, "No existe un usuario con ese correo.")
    else:
        form = PasswordResetRequestForm()

    return render(request, "login/password_reset_request.html", {"form": form})
def password_reset_confirm(request, token):
    try:
        usuario = Usuario.objects.get(reset_token=token)
    except Usuario.DoesNotExist:
        messages.error(request, "Token inválido o expirado.")
        return redirect("login")

    if request.method == "POST":
        nueva_contrasena = request.POST.get("nueva_contrasena")
        confirmar_contrasena = request.POST.get("confirmar_contrasena")

        if nueva_contrasena != confirmar_contrasena:
            messages.error(request, "Las contraseñas no coinciden.")
            return redirect(request.path)

        usuario.contrasena = make_password(nueva_contrasena)
        usuario.reset_token = ""  # limpiar token
        usuario.save()

        messages.success(request, "Contraseña actualizada correctamente. Puedes iniciar sesión.")
        return redirect("login")

    return render(request, "login/password_reset_confirm.html")
















# -------------------------
#  ADMINISTRADOR
# -------------------------

#LISTADO PRINCIPAL
@rol_required('administrador')
def admin_users_list(request):
    # seguridad: permitir solo administradores de sesión
    uid = request.session.get("usuario_id")
    if not uid:
        return redirect("login")
    try:
        user = Usuario.objects.get(id_usuario=uid)
        if user.rol != "administrador":
            messages.error(request, "No tienes permisos.")
            return redirect("admi_inicio")
    except Usuario.DoesNotExist:
        return redirect("login")

    q = request.GET.get("q", "").strip()
    rol = request.GET.get("rol", "")
    estado = request.GET.get("estado", "")
    page = int(request.GET.get("page", 1))
    per_page = int(request.GET.get("per_page", 10))

    users_qs = Usuario.objects.all().order_by('-fecha_registro')

    if q:
        users_qs = users_qs.filter(
            Q(nombre__icontains=q) | Q(apellido__icontains=q) | Q(correo__icontains=q)
        )
    if rol:
        users_qs = users_qs.filter(rol=rol)
    if estado:
        users_qs = users_qs.filter(estado=estado)

    paginator = Paginator(users_qs, per_page)
    page_obj = paginator.get_page(page)

    context = {
        "users": page_obj,
        "q": q,
        "rol": rol,
        "estado": estado,
        "page_obj": page_obj,
        "per_page": per_page,
    }
    return render(request, "administrador/usuarios_list.html", context)

#CREAR USUARIO
@rol_required('administrador')
def admin_users_create(request):
    uid = request.session.get("usuario_id")
    if not uid:
        return redirect("login")
    usuario_actual = Usuario.objects.get(id_usuario=uid)
    if usuario_actual.rol != "administrador":
        messages.error(request, "No tienes permisos.")
        return redirect("admi_inicio")

    if request.method == "POST":
        form = UsuarioForm(request.POST)
        if form.is_valid():
            nuevo = form.save(commit=False)
            # Si no mandaron contraseña, generamos una por defecto (mejor pedirla)
            pwd = request.POST.get("password_plain")
            from django.contrib.auth.hashers import make_password
            if pwd:
                nuevo.contrasena = make_password(pwd)
            else:
                nuevo.contrasena = make_password("Cambiar123!")
            nuevo.save()
            # guardar en historial
            UserChangeLog.objects.create(
                usuario=nuevo,
                quien=f"{usuario_actual.nombre} {usuario_actual.apellido}",
                accion="crear",
                detalle=f"Creado por admin id={usuario_actual.id_usuario}"
            )
            messages.success(request, "Usuario creado.")
            return redirect("admin_users_list")
    else:
        form = UsuarioForm()

    return render(request, "administrador/usuarios_form.html", {"form": form, "crear": True})

# EDITAR USUARIO
@rol_required('administrador')
def admin_users_edit(request, id_usuario):
    uid = request.session.get("usuario_id")
    if not uid:
        return redirect("login")
    usuario_actual = Usuario.objects.get(id_usuario=uid)
    if usuario_actual.rol != "administrador":
        messages.error(request, "No tienes permisos.")
        return redirect("admi_inicio")

    usuario = get_object_or_404(Usuario, id_usuario=id_usuario)

    if request.method == "POST":
        form = UsuarioForm(request.POST, instance=usuario)
        if form.is_valid():
            viejo = { "nombre": usuario.nombre, "apellido": usuario.apellido, "correo": usuario.correo, "rol": usuario.rol, "estado": usuario.estado }
            form.save()
            # registrar cambios
            UserChangeLog.objects.create(
                usuario=usuario,
                quien=f"{usuario_actual.nombre} {usuario_actual.apellido}",
                accion="editar",
                detalle=f"Antes: {viejo}"
            )
            messages.success(request, "Usuario actualizado.")
            return redirect("admin_users_list")
    else:
        form = UsuarioForm(instance=usuario)

    return render(request, "administrador/usuarios_form.html", {"form": form, "crear": False, "usuario_obj": usuario})

# SUSPENDER USUARIO
@rol_required('administrador')
def admin_users_suspend(request, id_usuario):
    uid = request.session.get("usuario_id")
    if not uid:
        return redirect("login")
    usuario_actual = Usuario.objects.get(id_usuario=uid)
    if usuario_actual.rol != "administrador":
        messages.error(request, "No tienes permisos.")
        return redirect("admi_inicio")

    usuario = get_object_or_404(Usuario, id_usuario=id_usuario)
    usuario.estado = "suspendido"
    usuario.save()
    UserChangeLog.objects.create(usuario=usuario, quien=f"{usuario_actual.nombre} {usuario_actual.apellido}", accion="suspender", detalle="Suspensión por administrador")
    messages.success(request, "Usuario suspendido (no eliminado).")
    return redirect("admin_users_list")

# RESTAURAR USUARIO
@rol_required('administrador')
def admin_users_restore(request, id_usuario):
    uid = request.session.get("usuario_id")
    if not uid:
        return redirect("login")
    usuario_actual = Usuario.objects.get(id_usuario=uid)
    if usuario_actual.rol != "administrador":
        messages.error(request, "No tienes permisos.")
        return redirect("admi_inicio")

    usuario = get_object_or_404(Usuario, id_usuario=id_usuario)
    usuario.estado = "activo"
    usuario.save()
    UserChangeLog.objects.create(usuario=usuario, quien=f"{usuario_actual.nombre} {usuario_actual.apellido}", accion="restaurar", detalle="Restaurado por administrador")
    messages.success(request, "Usuario reactivado.")
    return redirect("admin_users_deleted")

# LISTADO DE SUSPENDIDOS
@rol_required('administrador')
def admin_users_deleted(request):
    uid = request.session.get("usuario_id")
    if not uid:
        return redirect("login")
    usuario_actual = Usuario.objects.get(id_usuario=uid)
    if usuario_actual.rol != "administrador":
        messages.error(request, "No tienes permisos.")
        return redirect("admi_inicio")

    usuarios = Usuario.objects.filter(estado="suspendido").order_by("-fecha_registro")
    return render(request, "administrador/usuarios_deleted.html", {"usuarios": usuarios})

# EXPORTAR A 
@rol_required('administrador')
def admin_users_export_xlsx(request):
    uid = request.session.get("usuario_id")
    if not uid:
        return redirect("login")
    usuario_actual = Usuario.objects.get(id_usuario=uid)
    if usuario_actual.rol != "administrador":
        messages.error(request, "No tienes permisos.")
        return redirect("admi_inicio")

    usuarios = Usuario.objects.all().order_by("id_usuario")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["ID", "Nombre", "Apellido", "Correo", "Rol", "Estado", "Fecha registro"])
    for u in usuarios:
        ws.append([u.id_usuario, u.nombre, u.apellido, u.correo, u.rol, u.estado, u.fecha_registro])

    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)
    response = HttpResponse(stream.read(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response['Content-Disposition'] = 'attachment; filename=usuarios.xlsx'
    return response

# EXPORTAR A PDF
@rol_required('administrador')
def admin_users_export_pdf(request):
    uid = request.session.get("usuario_id")
    if not uid:
        return redirect("login")
    usuario_actual = Usuario.objects.get(id_usuario=uid)
    if usuario_actual.rol != "administrador":
        messages.error(request, "No tienes permisos.")
        return redirect("admi_inicio")

    usuarios = Usuario.objects.all().order_by("id_usuario")
    html = render_to_string("administrador/usuarios_pdf.html", {"usuarios": usuarios})
    result = io.BytesIO()
    pdf = pisa.pisaDocument(io.BytesIO(html.encode("UTF-8")), result)
    if not pdf.err:
        return HttpResponse(result.getvalue(), content_type='application/pdf')
    else:
        messages.error(request, "Error generando PDF")
        return redirect("admin_users_list")

# BUSQUEDA 
@rol_required('administrador')
def admin_users_api_search(request):
    q = request.GET.get("q", "").strip()
    rol = request.GET.get("rol", "")
    estado = request.GET.get("estado", "")
    qs = Usuario.objects.all().order_by('-fecha_registro')
    if q:
        qs = qs.filter(Q(nombre__icontains=q) | Q(apellido__icontains=q) | Q(correo__icontains=q))
    if rol:
        qs = qs.filter(rol=rol)
    if estado:
        qs = qs.filter(estado=estado)

    data = []
    for u in qs[:200]:  # limit
        data.append({
            "id": u.id_usuario,
            "nombre": u.nombre,
            "apellido": u.apellido,
            "correo": u.correo,
            "rol": u.rol,
            "estado": u.estado,
        })
    return JsonResponse({"results": data})
def inscribirse_jornada(request, jornada_id):
    jornada = get_object_or_404(Jornada, id=jornada_id)

    # Verificar si la jornada está llena antes de permitir inscripción
    if jornada.esta_llena:
        messages.error(request, 'Lo sentimos, esta jornada ya no tiene cupos disponibles.')
        return redirect('residente_ver_jornada', id_jornada=jornada.id_jornada)

    # Verificar si el usuario ya está inscrito
    if request.user.is_authenticated:
        inscripcion_existente = Inscripcion.objects.filter(
            usuario=request.user,
            jornada=jornada
        ).exists()
        if inscripcion_existente:
            messages.warning(request, 'Ya estás inscrito en esta jornada.')
            return redirect('residente_ver_jornada', id_jornada=jornada.id_jornada)

    if request.method == 'POST':
        form = InscripcionForm(request.POST)
        if form.is_valid():
            inscripcion = form.save(commit=False)
            inscripcion.fecha_inscripcion = timezone.now()
            inscripcion.save()
            messages.success(request, '¡Te has inscrito exitosamente!')
            return redirect('residente_ver_jornada', id_jornada=jornada.id_jornada)
    else:
        form = InscripcionForm(initial={'jornada': jornada.id, 'usuario': request.user.id})

    return render(request, 'residente/inscripcion.html', {'form': form, 'jornada': jornada})


@rol_required('residente')
def cancelar_inscripcion(request, jornada_id):
    """Vista para cancelar una inscripción a una jornada"""
    jornada = get_object_or_404(Jornada, id_jornada=jornada_id)
    
    if request.method == 'POST':
        # Eliminar la inscripción del usuario actual
        inscripcion_eliminada = Inscripcion.objects.filter(
            usuario=request.user,
            jornada=jornada
        ).delete()
        
        if inscripcion_eliminada[0] > 0:
            messages.success(request, 'Tu inscripción ha sido cancelada exitosamente.')
        else:
            messages.error(request, 'No se encontró tu inscripción en esta jornada.')
    
    return redirect('residente_ver_jornada', id_jornada=jornada.id_jornada)

# CREAR JORNADA
@rol_required('administrador')
def admi_creacion_jornadas(request):
    if request.method == "POST":
        titulo = request.POST.get("titulo")
        descripcion = request.POST.get("descripcion")
        fecha = request.POST.get("fecha")
        hora = request.POST.get("hora")
        barrio = request.POST.get("barrio")
        direccion = request.POST.get("direccion")
        tipo_material = request.POST.get("tipo_material")
        cupo_maximo = request.POST.get("cupo_maximo")
        estado = request.POST.get("estado")

        Jornada.objects.create(
            titulo=titulo,
            descripcion=descripcion,
            fecha=fecha,
            hora=hora,
            barrio=barrio,
            direccion=direccion,
            tipo_material=tipo_material,
            cupo_maximo=cupo_maximo,
            estado=estado
        )

        return redirect("admi_creacion_jornadas")

    # 🔥 Obtener todas las jornadas
    jornadas = Jornada.objects.all().order_by("-fecha")

    return render(request, "administrador/creacionjornadas.html", {
        "jornadas": jornadas
    })


@rol_required('administrador')
def admi_ver_participantes(request, jornada_id):
    """Vista para ver y gestionar los participantes de una jornada específica"""
    jornada = get_object_or_404(Jornada, id_jornada=jornada_id)
    
    # Obtener inscripciones de esta jornada
    inscripciones = Inscripcion.objects.filter(jornada_id=jornada_id).select_related('usuario')
    
    # Procesar observaciones
    participantes = []
    for inscripcion in inscripciones:
        obs = ObservacionAsistencia.objects.filter(inscripcion_id=inscripcion.id).first()
        temp_obs = ObservacionAsistencia(jornada_id=jornada_id) if not obs else obs
        participantes.append({
            'inscripcion': inscripcion,
            'usuario': inscripcion.usuario,
            'observacion': obs,
            'puede_registrar': obs is None or temp_obs.puede_registrar()
        })
    
    # Procesar formulario de observación
    if request.method == 'POST':
        inscripcion_id = request.POST.get('inscripcion_id')
        tipo = request.POST.get('asistencia')
        observacion_texto = request.POST.get('observaciones')
        
        try:
            inscripcion = Inscripcion.objects.get(id=inscripcion_id)
            temp_obs = ObservacionAsistencia(jornada_id=jornada_id)
            
            if not temp_obs.puede_registrar():
                messages.error(request, '❌ Ya no se puede registrar. El período de registro (24h) ha terminado.')
                return redirect('admi_ver_participantes', jornada_id=jornada_id)
            
            tipo_map = {
                'presente': 'presente',
                'ausente': 'ausente_sin_justificar',
                'tarde': 'llegada_tarde'
            }
            tipo_modelo = tipo_map.get(tipo, 'presente')
            puntos = ObservacionAsistencia.PUNTOS_POR_TIPO.get(tipo_modelo, 0)
            
            obs_existente = ObservacionAsistencia.objects.filter(inscripcion_id=inscripcion.id).first()
            
            if obs_existente:
                # La asistencia ya fue registrada - NO se permite edición
                messages.error(request, '❌ Ya se ha registrado la asistencia anteriormente. No se permite modificar registros de asistencia.')
                return redirect('admi_ver_participantes', jornada_id=jornada_id)
            else:
                ObservacionAsistencia.objects.create(
                    inscripcion_id=inscripcion.id,
                    usuario_id=inscripcion.usuario.id_usuario,
                    jornada_id=jornada_id,
                    tipo=tipo_modelo,
                    observacion=observacion_texto,
                    puntos_asignados=puntos
                )
                if puntos != 0:
                    Puntaje.objects.create(usuario=inscripcion.usuario, puntos=puntos)
                messages.success(request, f'✅ Observación registrada para {inscripcion.usuario.nombre}. Puntos: {puntos}')
                
        except Exception as e:
            messages.error(request, f'❌ Error: {str(e)}')
        
        return redirect('admi_ver_participantes', jornada_id=jornada_id)
    
    return render(request, "administrador/participantes_jornada.html", {
        'jornada': jornada,
        'participantes': participantes
    })


 # PANEL
@rol_required('administrador')
def admin_panel(request):
    if not request.session.get("usuario_id"):
        return redirect("login")
    return render(request, "administrador/asistencia.html")

# FORO
@rol_required('administrador')
def admi_foro_publicaciones(request):

    FECHA_CORTE = timezone.datetime(2025, 11, 23, tzinfo=timezone.get_current_timezone())

    publicaciones = TemaForo.objects.filter(
        fecha_publicacion__gte=FECHA_CORTE
    ).order_by("-fecha_publicacion")

    return render(request, "administrador/foro_publicaciones.html", {
        "publicaciones": publicaciones
    })

@rol_required('administrador')
def admi_publicacion_foro(request):

    if request.method == "POST":

        titulo = request.POST.get("titulo")
        contenido = request.POST.get("contenido")

        # Recoger correctamente el usuario logueado
        usuario_id = request.session.get("usuario_id")

        if not usuario_id:
            messages.error(request, "Debe iniciar sesión para publicar.")
            return redirect("login")

        try:
            usuario = Usuario.objects.get(id_usuario=usuario_id)

            TemaForo.objects.create(
                titulo=titulo,
                contenido=contenido,
                id_usuario=usuario,
                fecha_publicacion=timezone.now()
            )

            messages.success(request, "¡Publicación creada exitosamente! 🎉")
            return redirect("admi_foro_publicaciones")

        except Exception as e:
            messages.error(request, f"Error al guardar la publicación: {e}")

    return render(request, "administrador/publicacion_foro.html")
@rol_required('administrador')
def admi_recoleccion(request):
    return render(request, "administrador/recoleccion.html")

@rol_required('administrador')
def admi_recompensa(request):
    return render(request, "administrador/recompensa.html")

@rol_required('administrador')
def admi_educacion(request):
    return render(request, "administrador/educacion.html")

@rol_required('administrador')
def admi_contacto(request):
    return render(request, "administrador/contacto.html")
@rol_required('administrador')
def admi_inicio(request):
    return render(request, "administrador/inicio.html")

@rol_required('administrador')
def admi_asistencia(request):
    """Vista para el registro de asistencia de jornadas"""
    
    # Obtener jornadas activas con fecha no vencida para el selector
    fecha_hoy = timezone.now().date()
    jornadas = Jornada.objects.filter(
        estado='activa',
        fecha__gte=fecha_hoy
    ).order_by('-fecha')
    
    # Obtener inscripciones con sus observaciones para mostrar
    observaciones = []
    if request.GET.get('jornada'):
        try:
            jornada_id = int(request.GET.get('jornada'))
            inscripciones = Inscripcion.objects.filter(jornada_id=jornada_id).select_related('usuario')
            
            for inscripcion in inscripciones:
                # Obtener la última observación
                obs = ObservacionAsistencia.objects.filter(inscripcion_id=inscripcion.id).first()
                # Crear objeto temporal para verificar puede_registrar
                temp_obs = ObservacionAsistencia(jornada_id=jornada_id) if not obs else obs
                observaciones.append({
                    'inscripcion': inscripcion,
                    'usuario': inscripcion.usuario,
                    'observacion': obs,
                    'puede_registrar': obs is None or temp_obs.puede_registrar()
                })
        except ValueError:
            pass
    
    if request.method == 'POST':
        inscripcion_id = request.POST.get('inscripcion_id')
        tipo = request.POST.get('asistencia')
        observacion_texto = request.POST.get('observaciones')
        
        try:
            inscripcion = Inscripcion.objects.get(id=inscripcion_id)
            
            # Crear objeto observación temporal para verificar tiempo
            temp_obs = ObservacionAsistencia(jornada_id=inscripcion.jornada_id)
            
            # Verificar si puede registrar (dentro del tiempo permitido)
            if not temp_obs.puede_registrar():
                messages.error(request, '❌ Ya no se puede registrar. El período de registro (24 horas después del evento) ha terminado.')
                return redirect('admi_asistencia')
            
            # Verificar si ya existe una observación - BLOQUEO DE EDICIÓN
            obs_existente = ObservacionAsistencia.objects.filter(inscripcion_id=inscripcion.id).first()
            
            # Mapear el tipo del formulario al modelo
            tipo_map = {
                'presente': 'presente',
                'ausente': 'ausente_sin_justificar',
                'tarde': 'llegada_tarde'
            }
            tipo_modelo = tipo_map.get(tipo, 'presente')
            
            # Calcular puntos
            puntos = ObservacionAsistencia.PUNTOS_POR_TIPO.get(tipo_modelo, 0)
            
            if obs_existente:
                # La asistencia ya fue registrada - NO se permite edición
                messages.error(request, '❌ Ya se ha registrado la asistencia anteriormente. No se permite modificar registros de asistencia.')
                return redirect('admi_asistencia')
            else:
                # Crear nueva observación usando IDs en lugar de FK
                obs = ObservacionAsistencia.objects.create(
                    inscripcion_id=inscripcion.id,
                    usuario_id=inscripcion.usuario.id_usuario,
                    jornada_id=inscripcion.jornada_id,
                    tipo=tipo_modelo,
                    observacion=observacion_texto,
                    puntos_asignados=puntos
                )
                
                # Crear registro de puntaje
                if puntos != 0:
                    Puntaje.objects.create(
                        usuario=inscripcion.usuario,
                        puntos=puntos
                    )
                
                messages.success(request, f'✅ Observación registrada para {inscripcion.usuario.nombre}. Puntos: {puntos}')
            
        except Inscripcion.DoesNotExist:
            messages.error(request, '❌ Inscripción no encontrada.')
        except Exception as e:
            messages.error(request, f'❌ Error: {str(e)}')
        
        return redirect('admi_asistencia')
    
    return render(request, "administrador/asistencia.html", {
        'jornadas': jornadas,
        'observaciones': observaciones
    })

# CONFIGURACION
@rol_required('administrador')
def admi_configuracion(request):
    usuario_id = request.session.get("usuario_id")
    usuario = get_object_or_404(Usuario, id_usuario=usuario_id)

    if request.method == "POST":

        password_actual = request.POST.get("password_actual")
        password_nueva = request.POST.get("password_nueva")
        password_confirmacion = request.POST.get("password_confirmacion")

        # Verifica que sea este formulario
        if password_actual and password_nueva and password_confirmacion:

            # 1. Validar contraseña actual ENCRIPTADA
            if not check_password(password_actual, usuario.contrasena):
                messages.error(request, "❌ La contraseña actual es incorrecta.")
                return redirect("admi_configuracion")

            # 2. Validar coincidencia
            if password_nueva != password_confirmacion:
                messages.error(request, "❌ Las nuevas contraseñas no coinciden.")
                return redirect("admi_configuracion")

            # 3. Guardar nueva contraseña encriptada
            usuario.contrasena = make_password(password_nueva)
            usuario.save()

            messages.success(request, "✔ Contraseña actualizada. Inicia sesión nuevamente.")
            return redirect("login")

    return render(request, "administrador/configuracion.html", {"usuario": usuario})

# PANEL USUARIOS
@rol_required('administrador')
def panel_usuarios(request):
    busqueda = request.GET.get('q', '')
    estado_filtro = request.GET.get('estado', '')
    page_number = request.GET.get('page', 1)  # Página actual
    per_page = 10  # Usuarios por página

    # Tabla principal: excluir suspendidos
    usuarios_qs = Usuario.objects.exclude(estado='suspendido')

    if busqueda:
        usuarios_qs = usuarios_qs.filter(
            Q(nombre__icontains=busqueda) |
            Q(apellido__icontains=busqueda) |
            Q(correo__icontains=busqueda)
        )

    if estado_filtro:
        usuarios_qs = usuarios_qs.filter(estado=estado_filtro)

    # Paginador para usuarios activos
    paginator = Paginator(usuarios_qs, per_page)
    usuarios = paginator.get_page(page_number)

    # Tabla de suspendidos (también paginada si quieres)
    suspendidos_qs = Usuario.objects.filter(estado='suspendido')
    paginator_sus = Paginator(suspendidos_qs, per_page)
    suspendidos = paginator_sus.get_page(page_number)

    # Manejar asignación de puntaje
    if request.method == 'POST':
        form = PuntajeForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('panel_usuarios')
    else:
        form = PuntajeForm()

    return render(request, 'administrador/usuarios.html', {
        'usuarios': usuarios,
        'suspendidos': suspendidos,
        'busqueda': busqueda,
        'estado_filtro': estado_filtro,
        'form': form
    })
# AGREGAR DEL PANEL USUARIOS
@rol_required('administrador')
def agregar_usuario(request):
    uid = request.session.get("usuario_id")
    if not uid:
        return redirect("login")
    
    usuario_actual = Usuario.objects.get(id_usuario=uid)
    if usuario_actual.rol != "administrador":
        messages.error(request, "No tienes permisos.")
        return redirect("admi_inicio")

    if request.method == "POST":
        nombre = request.POST.get("nombre")
        apellido = request.POST.get("apellido")
        correo = request.POST.get("correo")
        contrasena = request.POST.get("contrasena")
        rol = request.POST.get("rol")
        estado = request.POST.get("estado")

        if Usuario.objects.filter(correo=correo).exists():
            messages.error(request, "El correo ya está registrado.")
            return redirect("agregar_usuario")

        nuevo = Usuario.objects.create(
            nombre=nombre,
            apellido=apellido,
            correo=correo,
            contrasena=make_password(contrasena),
            rol=rol,
            estado=estado
        )

        UserChangeLog.objects.create(
            usuario=nuevo,
            quien=f"{usuario_actual.nombre} {usuario_actual.apellido}",
            accion="crear",
            detalle=f"Creado por admin id={usuario_actual.id_usuario}"
        )

        messages.success(request, "Usuario creado correctamente.")
        return redirect("panel_usuarios")

    return render(request, "administrador/usuarios_agregar.html")

# REACTIVAR DEL PANEL USUARIOS
@rol_required('administrador')
def reactivar_usuario(request, id):
    uid = request.session.get("usuario_id")
    if not uid:
        return redirect("login")

    usuario_actual = Usuario.objects.get(id_usuario=uid)
    if usuario_actual.rol != "administrador":
        messages.error(request, "No tienes permisos.")
        return redirect("admi_inicio")

    usuario = get_object_or_404(Usuario, id_usuario=id)
    usuario.estado = "activo"  # Cambia el estado a activo
    usuario.save()

    UserChangeLog.objects.create(
        usuario=usuario,
        quien=f"{usuario_actual.nombre} {usuario_actual.apellido}",
        accion="reactivar",
        detalle="Usuario reactivado"
    )

    messages.success(request, "Usuario reactivado correctamente.")
    return redirect("panel_usuarios")

# EDITAR DEL PANEL USUARIOS
@rol_required('administrador')
def editar_usuario(request, id):
    uid = request.session.get("usuario_id")
    if not uid:
        return redirect("login")
    usuario_actual = Usuario.objects.get(id_usuario=uid)
    if usuario_actual.rol != "administrador":
        messages.error(request, "No tienes permisos.")
        return redirect("admi_inicio")

    usuario = get_object_or_404(Usuario, id_usuario=id)

    if request.method == "POST":
        viejo = {
            "nombre": usuario.nombre,
            "apellido": usuario.apellido,
            "correo": usuario.correo,
            "rol": usuario.rol,
            "estado": usuario.estado
        }

        usuario.nombre = request.POST.get("nombre")
        usuario.apellido = request.POST.get("apellido")
        usuario.correo = request.POST.get("correo")
        usuario.rol = request.POST.get("rol")
        usuario.estado = request.POST.get("estado")

        nueva_contra = request.POST.get("nueva_contrasena")
        if nueva_contra.strip() != "":
            usuario.contrasena = make_password(nueva_contra)

        usuario.save()

        UserChangeLog.objects.create(
            usuario=usuario,
            quien=f"{usuario_actual.nombre} {usuario_actual.apellido}",
            accion="editar",
            detalle=f"Antes: {viejo}"
        )

        messages.success(request, "Usuario actualizado correctamente.")
        return redirect("panel_usuarios")

    return render(request, "administrador/usuarios_editar.html", {"usuario": usuario})

# SUSPENDER DEL PANEL USUARIOS
@rol_required('administrador')
def suspender_usuario(request, id):
    uid = request.session.get("usuario_id")
    if not uid:
        return redirect("login")
    usuario_actual = Usuario.objects.get(id_usuario=uid)
    if usuario_actual.rol != "administrador":
        messages.error(request, "No tienes permisos.")
        return redirect("admi_inicio")

    usuario = get_object_or_404(Usuario, id_usuario=id)
    usuario.estado = "suspendido"
    usuario.save()

    UserChangeLog.objects.create(
        usuario=usuario,
        quien=f"{usuario_actual.nombre} {usuario_actual.apellido}",
        accion="suspender",
        detalle="Usuario suspendido"
    )

    messages.success(request, "Usuario suspendido correctamente.")
    return redirect("panel_usuarios")

@rol_required('administrador')
def eliminar_usuario(request, id_usuario):
    usuario = get_object_or_404(Usuario, id_usuario=id_usuario)

    try:
        usuario.delete()
    except IntegrityError:
        # Si no se puede eliminar, marcar como suspendido
        usuario.estado = 'suspendido'
        usuario.save()

    return redirect('panel_usuarios')


@rol_required('administrador')
def panel_puntajes(request):
    uid = request.session.get("usuario_id")
    if not uid:
        return redirect("login")
    
    usuario_actual = Usuario.objects.get(id_usuario=uid)
    if usuario_actual.rol != "administrador":
        messages.error(request, "No tienes permisos.")
        return redirect("admi_inicio")

    # Obtener todos los puntajes
    puntajes_qs = Puntaje.objects.select_related('usuario', 'jornada').order_by('-fecha')

    # Paginación
    page = request.GET.get('page', 1)
    per_page = 10
    paginator = Paginator(puntajes_qs, per_page)
    page_obj = paginator.get_page(page)

    return render(request, "administrador/asignar_puntaje.html", {
        "puntajes": page_obj,
        "page_obj": page_obj
    })

@rol_required('administrador')
def perfil_admin(request):
    usuario_id = request.session.get("usuario_id")
    if not usuario_id:
        return redirect("login")
    
    usuario = get_object_or_404(Usuario, id_usuario=usuario_id)
    
    # Solo administradores
    if usuario.rol != "administrador":
        messages.error(request, "No tienes permisos.")
        return redirect("admi_inicio")
    
    # Puntajes del administrador (si aplica)
    puntajes = Puntaje.objects.filter(usuario=usuario).order_by('-fecha')
    total_puntos = puntajes.aggregate(total=Sum('puntos'))['total'] or 0
    mayor_puntaje = puntajes.aggregate(mayor=Max('puntos'))['mayor'] or 0
    count = puntajes.count()
    promedio = (total_puntos / count) if count > 0 else 0
    promedio = round(promedio, 2)
    
    return render(request, "administrador/perfil.html", {
        "usuario": usuario,
        "puntajes": puntajes,
        "total_puntos": total_puntos,
        "mayor_puntaje": mayor_puntaje,
        "promedio": promedio
    })

@rol_required('administrador')
def historial_puntaje(request, id_usuario):
    usuario = get_object_or_404(Usuario, pk=id_usuario)
    puntajes = Puntaje.objects.filter(usuario=usuario).order_by('-fecha')
    
    if request.method == 'POST':
        form = AsignarPuntajeForm(request.POST)
        if form.is_valid():
            nuevo_puntaje = form.save(commit=False)
            nuevo_puntaje.usuario = usuario
            nuevo_puntaje.save()
            return redirect('historial_puntaje_admin', id_usuario=id_usuario)
    else:
        form = AsignarPuntajeForm()
    
    context = {
        'usuario': usuario,
        'puntajes': puntajes,
        'form': form,
    }
    return render(request, 'administrador/historial_puntaje.html', context)

@rol_required('administrador')
def cambiar_foto_admin(request):
    usuario_id = request.session.get("usuario_id")
    usuario = get_object_or_404(Usuario, id_usuario=usuario_id)

    # Solo administradores
    if usuario.rol != "administrador":
        messages.error(request, "No tienes permisos.")
        return redirect("admi_inicio")

    if request.method == "POST":
        foto = request.FILES.get("foto")
        if foto:
            usuario.foto = foto
            usuario.save()
            messages.success(request, "Foto de perfil actualizada.")
            return redirect("perfil_admin")  # redirige al perfil del admin

    return render(request, "administrador/cambiar_foto.html", {"usuario": usuario})

@rol_required('administrador')
def asignar_puntaje(request, id_usuario):
    usuario = get_object_or_404(Usuario, id_usuario=id_usuario)

    if request.method == "POST":
        form = PuntajeForm(request.POST)
        if form.is_valid():
            puntaje = form.save(commit=False)
            puntaje.usuario = usuario
            puntaje.save()
            messages.success(request, "Puntaje asignado correctamente.")
            return redirect("historial_puntaje", id_usuario=usuario.id_usuario)
    else:
        form = PuntajeForm()

    return render(request, "administrador/asignar_puntaje.html", {
        "usuario": usuario,
        "form": form
    })

@rol_required('administrador')
def admi_notificaciones(request):
    # Validar sesión del administrador
    usuario_id = request.session.get("usuario_id")
    if not usuario_id:
        return redirect("login")

    usuario = Usuario.objects.filter(id_usuario=usuario_id, rol="administrador").first()
    if not usuario:
        return redirect("login")

    # ---- FILTROS ----
    query = request.GET.get("buscar", "")
    tipo_filtro = request.GET.get("tipo", "")
    usuario_filtro = request.GET.get("usuario", "")

    notificaciones = Notificacion.objects.all()

    # Filtro por texto
    if query:
        notificaciones = notificaciones.filter(
            Q(mensaje__icontains=query) |
            Q(tipo__icontains=query)
        )

    # Filtro por tipo
    if tipo_filtro:
        notificaciones = notificaciones.filter(tipo=tipo_filtro)

    # Filtro por usuario
    if usuario_filtro:
        notificaciones = notificaciones.filter(usuario_id=usuario_filtro)

    notificaciones = notificaciones.order_by('-fecha_envio')

    # Obtener lista de usuarios para selector
    usuarios = Usuario.objects.all()

    # ---- ENVÍO DE NOTIFICACIONES ----
    if request.method == "POST":
        id_usuario = request.POST.get("usuario_id")
        tipo = request.POST.get("tipo")
        mensaje = request.POST.get("mensaje")

        if id_usuario and tipo and mensaje:
            Notificacion.objects.create(
                usuario_id=id_usuario,
                tipo=tipo,
                mensaje=mensaje
            )

            return redirect("admi_notificaciones")

    return render(request, "administrador/notificaciones.html", {
        "usuario": usuario,
        "notificaciones": notificaciones,
        "usuarios": usuarios,
        "query": query,
        "tipo_filtro": tipo_filtro,
        "usuario_filtro": usuario_filtro
    })

@rol_required('administrador')
def admi_eliminar_jornada(request, jornada_id):
    jornada = get_object_or_404(Jornada, id_jornada=jornada_id)
    jornada.delete()
    return redirect("admi_creacion_jornadas")

@rol_required('administrador')
def admi_modificar_jornada(request, jornada_id):
    jornada = get_object_or_404(Jornada, id_jornada=jornada_id)

    if request.method == "POST":
        form = JornadaForm(request.POST, instance=jornada)
        if form.is_valid():
            form.save()
            messages.success(request, "Jornada modificada correctamente.")
            return redirect("admi_creacion_jornadas")
    else:
        form = JornadaForm(instance=jornada)

    return render(request, "administrador/modificar_jornada.html", {"form": form, "jornada": jornada})


# ---------------------------
# PANEL RESIDENTE
# ---------------------------
@rol_required('residente')
def residente_lista_jornadas(request):
    # Obtener el usuario actual desde la sesión
    usuario_id = request.session.get("usuario_id")
    if not usuario_id:
        return redirect("login")
    
    # Obtener el usuario y su barrio
    try:
        usuario = Usuario.objects.get(id_usuario=usuario_id)
        barrio_usuario = usuario.barrio
    except Usuario.DoesNotExist:
        barrio_usuario = None
    
    # Fecha actual para filtrar jornadas no vencidas
    fecha_hoy = timezone.now().date()
    
    # Filtrar jornadas:
    # 1. Solo estado "activa"
    # 2. Solo jornadas con fecha no vencida (fecha >= hoy)
    # 3. Solo jornadas del mismo barrio del residente (si tiene barrio asignado)
    jornadas = Jornada.objects.filter(
        estado='activa',
        fecha__gte=fecha_hoy
    )
    
    # Si el usuario tiene barrio asignado, filtrar por barrio
    mensaje_vacio = None
    if barrio_usuario:
        jornadas = jornadas.filter(barrio=barrio_usuario)
        if not jornadas.exists():
            mensaje_vacio = f"No hay jornadas de reciclaje activas en tu barrio ({barrio_usuario})."
    
    jornadas = jornadas.order_by('fecha')

    return render(request, "residente/lista_jornadas.html", {
        "jornadas": jornadas,
        "mensaje_vacio": mensaje_vacio
    })

@rol_required('residente')
def residente_ver_jornada(request, id_jornada):
    # ⚡ Cambiado de id=id_jornada a id_jornada=id_jornada
    jornada = get_object_or_404(Jornada, id_jornada=id_jornada)
    
    # Verificar si el usuario ya está inscrito
    usuario_inscrito = False
    if request.user.is_authenticated:
        usuario_inscrito = Inscripcion.objects.filter(
            usuario=request.user,
            jornada=jornada
        ).exists()

    return render(request, "residente/ver_jornada.html", {
        "jornada": jornada,
        "usuario_inscrito": usuario_inscrito
    })

@rol_required('residente')
def residente_foro_publicaciones(request):

    FECHA_CORTE = timezone.datetime(2025, 11, 23, tzinfo=timezone.get_current_timezone())

    publicaciones = TemaForo.objects.filter(
        fecha_publicacion__gte=FECHA_CORTE
    ).order_by("-fecha_publicacion")

    return render(request, "residente/foro_publicaciones.html", {
        "publicaciones": publicaciones
    })

@rol_required('residente')
def residente_publicacion_foro(request):

    if request.method == "POST":

        titulo = request.POST.get("titulo")
        contenido = request.POST.get("contenido")

        # Recoger correctamente el usuario logueado
        usuario_id = request.session.get("usuario_id")

        if not usuario_id:
            messages.error(request, "Debe iniciar sesión para publicar.")
            return redirect("login")

        try:
            usuario = Usuario.objects.get(id_usuario=usuario_id)

            TemaForo.objects.create(
                titulo=titulo,
                contenido=contenido,
                id_usuario=usuario,
                fecha_publicacion=timezone.now()
            )

            messages.success(request, "¡Publicación creada exitosamente! 🎉")
            return redirect("residente_foro_publicaciones")

        except Exception as e:
            messages.error(request, f"Error al guardar la publicación: {e}")

    return render(request, "residente/publicacion_foro.html")

@rol_required('residente')
def residente_panel(request):
    return render(request, "residente/panel.html")


@rol_required('residente')
def residente_index(request):
    return render(request, "residente/index.html")

@rol_required('residente')
def residente_inicio(request):
    usuario_id = request.session.get("usuario_id")
    if not usuario_id:
        return redirect("login")
    
    usuario = get_object_or_404(Usuario, id_usuario=usuario_id)
    return render(request, 'residente/inicio.html', {'usuario': usuario})

@rol_required('residente')
def residente_inscripcion(request, id_jornada):
    jornada = get_object_or_404(Jornada, id_jornada=id_jornada)
    # lógica de inscripción...
    return render(request, "residente/inscripcion.html", {"jornada": jornada})

@rol_required('residente')
def residente_configuracion(request):
    usuario_id = request.session.get("usuario_id")
    usuario = get_object_or_404(Usuario, id_usuario=usuario_id)

    if request.method == "POST":

        password_actual = request.POST.get("password_actual")
        password_nueva = request.POST.get("password_nueva")
        password_confirmacion = request.POST.get("password_confirmacion")

        # Verifica que sea este formulario
        if password_actual and password_nueva and password_confirmacion:

            # 1. Validar contraseña actual ENCRIPTADA
            if not check_password(password_actual, usuario.contrasena):
                messages.error(request, "❌ La contraseña actual es incorrecta.")
                return redirect("residente_configuracion")

            # 2. Validar coincidencia
            if password_nueva != password_confirmacion:
                messages.error(request, "❌ Las nuevas contraseñas no coinciden.")
                return redirect("residente_configuracion")

            # 3. Guardar nueva contraseña encriptada
            usuario.contrasena = make_password(password_nueva)
            usuario.save()

            messages.success(request, "✔ Contraseña actualizada. Inicia sesión nuevamente.")
            return redirect("login")

    return render(request, "residente/configuracion.html", {"usuario": usuario})

@rol_required('residente')
def residente_recoleccion(request):
    return render(request, "residente/recoleccion.html")

@rol_required('residente')
def residente_cat_recompensas(request):
    return render(request, "residente/cat_recompensas.html")

@login_required
def api_recompensas(request):
    from django.http import JsonResponse
    
    recompensas = Recompensa.objects.filter(activa=True).order_by('categoria', 'nombre')
    
    data = list(recompensas.values(
        'id', 'nombre', 'descripcion', 'puntos', 'categoria', 'stock', 'activa', 'imagen_url'
    ))
    
    categorias_con_activas = Recompensa.objects.filter(activa=True).values_list('categoria', flat=True).distinct()
    
    usuario_id = request.session.get("usuario_id")
    puntos_usuario = 0
    if usuario_id:
        puntos_usuario = Puntaje.objects.filter(usuario_id=usuario_id).aggregate(total=models.Sum('puntos'))['total'] or 0
    
    return JsonResponse({
        'recompensas': data,
        'categorias': list(categorias_con_activas),
        'puntos_usuario': puntos_usuario
    })

@login_required
def api_historial_canjes(request):
    from django.http import JsonResponse
    
    usuario_id = request.session.get("usuario_id")
    if not usuario_id:
        return JsonResponse({'error': 'No autenticado'}, status=401)
    
    canjes = CanjeRecompensa.objects.filter(usuario_id=usuario_id).select_related('recompensa').order_by('-fecha_canje')
    
    data = list(canjes.values(
        'id', 'puntos_utilizados', 'fecha_canje',
        recompensa_nombre=models.F('recompensa__nombre'),
        recompensa_categoria=models.F('recompensa__categoria')
    ))
    
    return JsonResponse({'canjes': data})

@login_required
def api_crear_canje(request):
    from django.http import JsonResponse
    import json
    
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)
    
    usuario_id = request.session.get("usuario_id")
    if not usuario_id:
        return JsonResponse({'error': 'No autenticado'}, status=401)
    
    try:
        data = json.loads(request.body)
        recompensa_id = data.get('recompensa_id')
        
        recompensa = Recompensa.objects.get(id=recompensa_id, activa=True)
        usuario = Usuario.objects.get(id_usuario=usuario_id)
        
        puntaje_total = Puntaje.objects.filter(usuario=usuario).aggregate(total=models.Sum('puntos'))['total'] or 0
        
        if puntaje_total < recompensa.puntos:
            return JsonResponse({'error': 'Puntos insuficientes'}, status=400)
        
        canje = CanjeRecompensa.objects.create(
            usuario=usuario,
            recompensa=recompensa,
            puntos_utilizados=recompensa.puntos
        )
        
        return JsonResponse({'success': True, 'canje_id': canje.id})
    except Recompensa.DoesNotExist:
        return JsonResponse({'error': 'Recompensa no encontrada'}, status=404)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@login_required
def api_recompensas_admin(request):
    from django.http import JsonResponse
    
    recompensas = Recompensa.objects.all().order_by('-fecha_creacion')
    data = list(recompensas.values(
        'id', 'nombre', 'descripcion', 'puntos', 'categoria', 'stock', 'activa', 'imagen_url', 'fecha_creacion'
    ))
    
    return JsonResponse({'recompensas': data})

@login_required
def api_recompensa_crear(request):
    from django.http import JsonResponse
    import json
    
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)
    
    try:
        data = json.loads(request.body)
        Recompensa.objects.create(
            nombre=data.get('nombre'),
            descripcion=data.get('descripcion', ''),
            puntos=int(data.get('puntos', 0)),
            categoria=data.get('categoria'),
            stock=int(data.get('stock', 0)),
            activa=data.get('activa', True),
            imagen_url=data.get('imagen_url', '')
        )
        return JsonResponse({'success': True})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@login_required
def api_recompensa_actualizar(request, recompensa_id):
    from django.http import JsonResponse
    import json
    
    if request.method != 'PUT':
        return JsonResponse({'error': 'Método no permitido'}, status=405)
    
    try:
        recompensa = Recompensa.objects.get(id=recompensa_id)
        data = json.loads(request.body)
        
        recompensa.nombre = data.get('nombre', recompensa.nombre)
        recompensa.descripcion = data.get('descripcion', recompensa.descripcion)
        recompensa.puntos = int(data.get('puntos', recompensa.puntos))
        recompensa.categoria = data.get('categoria', recompensa.categoria)
        recompensa.stock = int(data.get('stock', recompensa.stock))
        recompensa.activa = data.get('activa', recompensa.activa)
        recompensa.imagen_url = data.get('imagen_url', recompensa.imagen_url)
        recompensa.save()
        
        return JsonResponse({'success': True})
    except Recompensa.DoesNotExist:
        return JsonResponse({'error': 'No encontrada'}, status=404)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@login_required
def api_todos_los_canjes(request):
    from django.http import JsonResponse
    
    canjes = CanjeRecompensa.objects.select_related('usuario', 'recompensa').order_by('-fecha_canje')[:100]
    data = list(canjes.values(
        'id', 'puntos_utilizados', 'fecha_canje',
        usuario_nombre=models.F('usuario__nombre'),
        usuario_apellido=models.F('usuario__apellido'),
        recompensa_nombre=models.F('recompensa__nombre'),
        recompensa_categoria=models.F('recompensa__categoria')
    ))
    
    return JsonResponse({'canjes': data})

@rol_required('residente')
def residente_como_participar(request):
    return render(request, "residente/como_participar.html")

@rol_required('residente')
def residente_educacion(request):
    return render(request, "residente/educacion.html")

@rol_required('residente')
def residente_contacto(request):
    return render(request, "residente/contacto.html")

@rol_required('residente')
def perfil_residente(request):
    usuario_id = request.session.get("usuario_id")
    usuario = get_object_or_404(Usuario, id_usuario=usuario_id)

    puntajes = Puntaje.objects.filter(usuario=usuario).order_by('-fecha')

    # total de puntos (agregado)
    total_puntos = puntajes.aggregate(total=Sum('puntos'))['total'] or 0

    # mayor puntaje (Max) - asegúrate de importar Max como mostré arriba
    mayor_puntaje = puntajes.aggregate(mayor=Max('puntos'))['mayor'] or 0

    # cuenta y promedio (evitar llamadas repetidas a .count())
    count = puntajes.count()
    promedio = (total_puntos / count) if count > 0 else 0
    promedio = round(promedio, 2)

    return render(request, 'residente/perfil.html', {
        'usuario': usuario,
        'puntajes': puntajes,
        'total_puntos': total_puntos,
        'mayor_puntaje': mayor_puntaje,
        'promedio': promedio,
    })
 
@rol_required('residente')       
def cambiar_foto(request):
    usuario_id = request.session.get("usuario_id")
    usuario = get_object_or_404(Usuario, id_usuario=usuario_id)

    if request.method == "POST":
        foto = request.FILES.get("foto")
        if foto:
            usuario.foto = foto
            usuario.save()
            return redirect("perfil_residente")

    return render(request, "residente/cambiar_foto.html", {"usuario": usuario})

@rol_required('residente')
def residente_notificaciones(request):

    # Validar sesión del administrador
    usuario_id = request.session.get("usuario_id")
    if not usuario_id:
        return redirect("login")

    # Obtener usuario desde tu tabla personalizada
    usuario = Usuario.objects.filter(id_usuario=usuario_id).first()
    if not usuario:
        return redirect("login")

    # Cargar notificaciones correctamente
    notificaciones = Notificacion.objects.filter(
        usuario_id=usuario.id_usuario
    ).order_by('-fecha_envio')

    return render(request, "residente/notificaciones.html", {
        "usuario": usuario,
        "notificaciones": notificaciones
    })








# ---------------------------
# PANEL ORGANIZADOR
# ---------------------------

# CREAR JORNADA
@rol_required('organizador')
def organizador_creacion_jornadas(request):
    print("DEBUG SESION:", request.session.get("usuario_id"), request.session.get("usuario_rol"))

    # Obtener el usuario actual desde la sesión
    usuario_id = request.session.get("usuario_id")
    if not usuario_id:
        return redirect("login")
    
    # Obtener el objeto Usuario
    try:
        usuario = Usuario.objects.get(id_usuario=usuario_id)
    except Usuario.DoesNotExist:
        messages.error(request, '❌ Usuario no encontrado.')
        return redirect("login")

    if request.method == "POST":
        titulo = request.POST.get("titulo")
        descripcion = request.POST.get("descripcion")
        fecha = request.POST.get("fecha")
        hora = request.POST.get("hora")
        barrio = request.POST.get("barrio")
        direccion = request.POST.get("direccion")
        tipo_material = request.POST.get("tipo_material")
        cupo_maximo = request.POST.get("cupo_maximo")
        estado = request.POST.get("estado")

        Jornada.objects.create(
            titulo=titulo,
            descripcion=descripcion,
            fecha=fecha,
            hora=hora,
            barrio=barrio,
            direccion=direccion,
            tipo_material=tipo_material,
            cupo_maximo=cupo_maximo,
            estado=estado,
            id_organizador=usuario  # Asignar el organizador actual
        )

        return redirect("organizador_creacion_jornadas")

    # Mostrar las jornadas creadas por este organizador O las que no tienen organizador asignado
    # (para que puedan ser reclamadas)
    jornadas = Jornada.objects.filter(
        models.Q(id_organizador_id=usuario_id) | models.Q(id_organizador__isnull=True)
    ).order_by("-fecha")

    return render(request, "organizador/creacionjornadas.html", {
            "jornadas": jornadas
        })

@rol_required('organizador')
def organizador_eliminar_jornada(request, jornada_id):
    jornada = get_object_or_404(Jornada, id_jornada=jornada_id)
    jornada.delete()
    return redirect("organizador_creacion_jornadas")

@rol_required('organizador')
def organizador_modificar_jornada(request, jornada_id):
    jornada = get_object_or_404(Jornada, id_jornada=jornada_id)

    if request.method == "POST":
        form = JornadaForm(request.POST, instance=jornada)
        if form.is_valid():
            form.save()
            messages.success(request, "Jornada modificada correctamente.")
            return redirect("organizador_creacion_jornadas")
    else:
        form = JornadaForm(instance=jornada)

    return render(request, "organizador/modificar_jornada.html", {"form": form, "jornada": jornada})


@rol_required('organizador')
def organizador_ver_participantes(request, jornada_id):
    """Vista para ver y gestionar los participantes de una jornada específica (organizador)"""
    # Obtener el usuario actual desde la sesión
    usuario_id = request.session.get("usuario_id")
    if not usuario_id:
        return redirect("login")
    
    jornada = get_object_or_404(Jornada, id_jornada=jornada_id)
    
    # VERIFICACIÓN CRÍTICA: Solo el organizador asignado puede ver y gestionar participantes
    if jornada.id_organizador_id != usuario_id:
        messages.error(request, '❌ No tienes permiso para ver esta jornada. Solo el organizador asignado puede acceder.')
        return redirect('organizador_asistencia')
    
    # Obtener inscripciones de esta jornada
    inscripciones = Inscripcion.objects.filter(jornada_id=jornada_id).select_related('usuario')
    
    # Procesar observaciones
    participantes = []
    for inscripcion in inscripciones:
        obs = ObservacionAsistencia.objects.filter(inscripcion_id=inscripcion.id).first()
        temp_obs = ObservacionAsistencia(jornada_id=jornada_id) if not obs else obs
        participantes.append({
            'inscripcion': inscripcion,
            'usuario': inscripcion.usuario,
            'observacion': obs,
            'puede_registrar': obs is None or temp_obs.puede_registrar()
        })
    
    # Procesar formulario de observación
    if request.method == 'POST':
        inscripcion_id = request.POST.get('inscripcion_id')
        tipo = request.POST.get('asistencia')
        observacion_texto = request.POST.get('observaciones')
        
        try:
            inscripcion = Inscripcion.objects.get(id=inscripcion_id)
            temp_obs = ObservacionAsistencia(jornada_id=jornada_id)
            
            if not temp_obs.puede_registrar():
                messages.error(request, '❌ Ya no se puede registrar. El período de registro (24h) ha terminado.')
                return redirect('organizador_ver_participantes', jornada_id=jornada_id)
            
            tipo_map = {
                'presente': 'presente',
                'ausente': 'ausente_sin_justificar',
                'tarde': 'llegada_tarde'
            }
            tipo_modelo = tipo_map.get(tipo, 'presente')
            puntos = ObservacionAsistencia.PUNTOS_POR_TIPO.get(tipo_modelo, 0)
            
            obs_existente = ObservacionAsistencia.objects.filter(inscripcion_id=inscripcion.id).first()
            
            if obs_existente:
                # La asistencia ya fue registrada - NO se permite edición
                messages.error(request, '❌ Ya se ha registrado la asistencia anteriormente. No se permite modificar registros de asistencia.')
                return redirect('organizador_ver_participantes', jornada_id=jornada_id)
            else:
                ObservacionAsistencia.objects.create(
                    inscripcion_id=inscripcion.id,
                    usuario_id=inscripcion.usuario.id_usuario,
                    jornada_id=jornada_id,
                    tipo=tipo_modelo,
                    observacion=observacion_texto,
                    puntos_asignados=puntos
                )
                if puntos != 0:
                    Puntaje.objects.create(usuario=inscripcion.usuario, puntos=puntos)
                messages.success(request, f'✅ Observación registrada para {inscripcion.usuario.nombre}. Puntos: {puntos}')
                
        except Exception as e:
            messages.error(request, f'❌ Error: {str(e)}')
        
        return redirect('organizador_ver_participantes', jornada_id=jornada_id)
    
    return render(request, "organizador/participantes_jornada.html", {
        'jornada': jornada,
        'participantes': participantes
    })

# FORO
@rol_required('organizador')
def organizador_foro_publicaciones(request):

    FECHA_CORTE = timezone.datetime(2025, 11, 23, tzinfo=timezone.get_current_timezone())

    publicaciones = TemaForo.objects.filter(
        fecha_publicacion__gte=FECHA_CORTE
    ).order_by("-fecha_publicacion")

    return render(request, "organizador/foro_publicaciones.html", {
        "publicaciones": publicaciones
    })

@rol_required('organizador')
def organizador_publicacion_foro(request):

    if request.method == "POST":

        titulo = request.POST.get("titulo")
        contenido = request.POST.get("contenido")

        # Recoger correctamente el usuario logueado
        usuario_id = request.session.get("usuario_id")

        if not usuario_id:
            messages.error(request, "Debe iniciar sesión para publicar.")
            return redirect("login")

        try:
            usuario = Usuario.objects.get(id_usuario=usuario_id)

            TemaForo.objects.create(
                titulo=titulo,
                contenido=contenido,
                id_usuario=usuario,
                fecha_publicacion=timezone.now()
            )

            messages.success(request, "¡Publicación creada exitosamente! 🎉")
            return redirect("organizador_foro_publicaciones")

        except Exception as e:
            messages.error(request, f"Error al guardar la publicación: {e}")

    return render(request, "organizador/publicacion_foro.html")

@rol_required('organizador')
def organizador_recoleccion(request):
    return render(request, "organizador/recoleccion.html")

@rol_required('organizador')
def organizador_recompensa(request):
    return render(request, "organizador/recompensa.html")

@rol_required('organizador')
def organizador_educacion(request):
    return render(request, "organizador/educacion.html")

@rol_required('organizador')
def organizador_contacto(request):
    return render(request, "organizador/contacto.html")

@rol_required('organizador')
def organizador_inicio(request):
    return render(request, "organizador/inicio.html")

@rol_required('organizador')
def organizador_asistencia(request):
    """Vista para el registro de asistencia de jornadas (organizador)"""
    
    # Obtener el usuario actual desde la sesión
    usuario_id = request.session.get("usuario_id")
    if not usuario_id:
        return redirect("login")
    
    # Los organizadores pueden ver TODAS las jornadas activas (sin importar barrio)
    # Solo se filtran por estado 'activa' y fecha no vencida
    fecha_hoy = timezone.now().date()
    jornadas = Jornada.objects.filter(
        estado='activa',
        fecha__gte=fecha_hoy
    ).order_by('-fecha')
    
    # Obtener inscripciones con sus observaciones para mostrar
    observaciones = []
    if request.GET.get('jornada'):
        try:
            jornada_id = int(request.GET.get('jornada'))
            inscripciones = Inscripcion.objects.filter(jornada_id=jornada_id).select_related('usuario')
            
            for inscripcion in inscripciones:
                # Obtener la última observación
                obs = ObservacionAsistencia.objects.filter(inscripcion_id=inscripcion.id).first()
                # Crear objeto temporal para verificar puede_registrar
                temp_obs = ObservacionAsistencia(jornada_id=jornada_id) if not obs else obs
                observaciones.append({
                    'inscripcion': inscripcion,
                    'usuario': inscripcion.usuario,
                    'observacion': obs,
                    'puede_registrar': obs is None or temp_obs.puede_registrar()
                })
        except ValueError:
            pass
    
    if request.method == 'POST':
        inscripcion_id = request.POST.get('inscripcion_id')
        tipo = request.POST.get('asistencia')
        observacion_texto = request.POST.get('observaciones')
        
        try:
            inscripcion = Inscripcion.objects.get(id=inscripcion_id)
            jornada = Jornada.objects.get(id_jornada=inscripcion.jornada_id)
            
            # VERIFICACIÓN CRÍTICA: Solo el organizador asignado puede registrar asistencia
            if jornada.id_organizador_id != usuario_id:
                messages.error(request, '❌ No tienes permiso para registrar asistencia en esta jornada. Solo el organizador asignado puede hacerlo.')
                return redirect('organizador_asistencia')
            
            # Crear objeto observación temporal para verificar tiempo
            temp_obs = ObservacionAsistencia(jornada_id=inscripcion.jornada_id)
            
            # Verificar si puede registrar (dentro del tiempo permitido)
            if not temp_obs.puede_registrar():
                messages.error(request, '❌ Ya no se puede registrar. El período de registro (24 horas después del evento) ha terminado.')
                return redirect('organizador_asistencia')
            
            # Mapear el tipo del formulario al modelo
            tipo_map = {
                'presente': 'presente',
                'ausente': 'ausente_sin_justificar',
                'tarde': 'llegada_tarde'
            }
            tipo_modelo = tipo_map.get(tipo, 'presente')
            
            # Calcular puntos
            puntos = ObservacionAsistencia.PUNTOS_POR_TIPO.get(tipo_modelo, 0)
            
            # Verificar si ya existe una observación - BLOQUEO DE EDICIÓN
            obs_existente = ObservacionAsistencia.objects.filter(inscripcion_id=inscripcion.id).first()
            
            if obs_existente:
                # La asistencia ya fue registrada - NO se permite edición
                messages.error(request, '❌ Ya se ha registrado la asistencia anteriormente. No se permite modificar registros de asistencia.')
                return redirect('organizador_asistencia')
            else:
                # Crear nueva observación usando IDs en lugar de FK
                obs = ObservacionAsistencia.objects.create(
                    inscripcion_id=inscripcion.id,
                    usuario_id=inscripcion.usuario.id_usuario,
                    jornada_id=inscripcion.jornada_id,
                    tipo=tipo_modelo,
                    observacion=observacion_texto,
                    puntos_asignados=puntos
                )
                
                # Crear registro de puntaje
                if puntos != 0:
                    Puntaje.objects.create(
                        usuario=inscripcion.usuario,
                        puntos=puntos
                    )
                
                messages.success(request, f'✅ Observación registrada para {inscripcion.usuario.nombre}. Puntos: {puntos}')
            
        except Inscripcion.DoesNotExist:
            messages.error(request, '❌ Inscripción no encontrada.')
        except Jornada.DoesNotExist:
            messages.error(request, '❌ Jornada no encontrada.')
        except Exception as e:
            messages.error(request, f'❌ Error: {str(e)}')
        
        return redirect('organizador_asistencia')
    
    return render(request, "organizador/asistencia.html", {
        'jornadas': jornadas,
        'observaciones': observaciones
    })

# CONFIGURACION
@rol_required('organizador')
def organizador_configuracion(request):
    usuario_id = request.session.get("usuario_id")
    usuario = get_object_or_404(Usuario, id_usuario=usuario_id)

    if request.method == "POST":

        password_actual = request.POST.get("password_actual")
        password_nueva = request.POST.get("password_nueva")
        password_confirmacion = request.POST.get("password_confirmacion")

        # Verifica que sea este formulario
        if password_actual and password_nueva and password_confirmacion:

            # 1. Validar contraseña actual ENCRIPTADA
            if not check_password(password_actual, usuario.contrasena):
                messages.error(request, "❌ La contraseña actual es incorrecta.")
                return redirect("organizador_configuracion")

            # 2. Validar coincidencia
            if password_nueva != password_confirmacion:
                messages.error(request, "❌ Las nuevas contraseñas no coinciden.")
                return redirect("organizador_configuracion")

            # 3. Guardar nueva contraseña encriptada
            usuario.contrasena = make_password(password_nueva)
            usuario.save()

            messages.success(request, "✔ Contraseña actualizada. Inicia sesión nuevamente.")
            return redirect("login")

    return render(request, "organizador/configuracion.html", {"usuario": usuario})

@rol_required('organizador')
def perfil_organizador(request):
        usuario_id = request.session.get("usuario_id")
        usuario = get_object_or_404(Usuario, id_usuario=usuario_id)

        puntajes = Puntaje.objects.filter(usuario=usuario).order_by('-fecha')

        # total de puntos (agregado)
        total_puntos = puntajes.aggregate(total=Sum('puntos'))['total'] or 0

        # mayor puntaje (Max) - asegúrate de importar Max como mostré arriba
        mayor_puntaje = puntajes.aggregate(mayor=Max('puntos'))['mayor'] or 0

        # cuenta y promedio (evitar llamadas repetidas a .count())
        count = puntajes.count()
        promedio = (total_puntos / count) if count > 0 else 0
        promedio = round(promedio, 2)

        return render(request, 'organizador/perfil.html', {
            'usuario': usuario,
            'puntajes': puntajes,
            'total_puntos': total_puntos,
            'mayor_puntaje': mayor_puntaje,
            'promedio': promedio,
        })
            
@rol_required('organizador')
def cambiar_foto_organizador(request):
    usuario_id = request.session.get("usuario_id")
    usuario = get_object_or_404(Usuario, id_usuario=usuario_id)

    # Solo administradores
    if usuario.rol != "organizador":
        messages.error(request, "No tienes permisos.")
        return redirect("organizador_inicio")

    if request.method == "POST":
        foto = request.FILES.get("foto")
        if foto:
            usuario.foto = foto
            usuario.save()
            messages.success(request, "Foto de perfil actualizada.")
            return redirect("perfil_organizador")  # redirige al perfil del admin

    return render(request, "organizador/cambiar_foto.html", {"usuario": usuario})


@rol_required('organizador')
def organizador_notificaciones(request):

    # Validar sesión del administrador
    usuario_id = request.session.get("usuario_id")
    if not usuario_id:
        return redirect("login")

    # Obtener usuario desde tu tabla personalizada
    usuario = Usuario.objects.filter(id_usuario=usuario_id).first()
    if not usuario:
        return redirect("login")

    # Cargar notificaciones correctamente
    notificaciones = Notificacion.objects.filter(
        usuario_id=usuario.id_usuario
    ).order_by('-fecha_envio')

    return render(request, "organizador/notificaciones.html", {
        "usuario": usuario,
        "notificaciones": notificaciones
    })



# ---------------------------
# PANEL USUARIO
# ---------------------------

def usuario_inicio(request):
    return render(request, "usuario/inicio.html")

def usuario_como_participar(request):
    return render(request, "usuario/como_participar.html")

def usuario_educacion(request):
    return render(request, "usuario/educacion.html")

def usuario_contacto(request):
    return render(request, "usuario/contacto.html")


def usuario_foro_publicaciones(request):

    FECHA_CORTE = timezone.datetime(2025, 11, 23, tzinfo=timezone.get_current_timezone())

    publicaciones = TemaForo.objects.filter(
        fecha_publicacion__gte=FECHA_CORTE
    ).order_by("-fecha_publicacion")

    return render(request, "usuario/foro_publicaciones.html", {
        "publicaciones": publicaciones
    })



# ---------------------------
# LOGOUT
# ---------------------------

def logout_view(request):
    # Elimina la sesión completa
    request.session.flush()
    messages.success(request, "Sesión cerrada correctamente.")
    
    return redirect('login')  # Cambia 'login' si tu url del login tiene otro nombre

