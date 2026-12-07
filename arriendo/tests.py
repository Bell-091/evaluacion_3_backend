from django.conf import settings
from django.contrib import admin
from django.contrib.auth.models import Group, Permission, User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.decorators import permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.test import APIClient

from .models import Maquinaria, TipoFaena


class ConfiguracionAdminYUsuariosTests(TestCase):
    """Verifica idioma es-ES, personalización Admin, grupo limitado y usuarios."""

    def test_admin_configurado_en_espanol_y_personalizado(self):
        self.assertEqual(settings.LANGUAGE_CODE, 'es-ES')
        self.assertIn('RentMaq', admin.site.site_header)
        self.assertIn('Bienvenido', admin.site.index_title)

        response = self.client.get('/admin/login/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'RentMaq Chile')

    def test_poblar_datos_crea_grupo_limitado_y_usuario_sin_privilegios(self):
        call_command('poblar_datos')

        admin_user = User.objects.get(username='admin')
        self.assertTrue(admin_user.is_superuser)
        self.assertTrue(admin_user.is_staff)

        operador = User.objects.get(username='operador_limitado')
        self.assertFalse(operador.is_superuser)
        self.assertFalse(operador.is_staff)

        grupo = Group.objects.get(name='Consulta_API_Limitada')
        self.assertIn(grupo, operador.groups.all())

        permisos_codenames = set(grupo.permissions.values_list('codename', flat=True))
        self.assertEqual(permisos_codenames, {'view_maquinaria', 'view_tipofaena'})
        self.assertTrue(operador.has_perm('arriendo.view_maquinaria'))
        self.assertFalse(operador.has_perm('arriendo.add_maquinaria'))
        self.assertFalse(operador.has_perm('arriendo.change_maquinaria'))
        self.assertFalse(operador.has_perm('arriendo.delete_maquinaria'))


class ApiCrudYJwtTests(TestCase):
    """Verifica CRUD completo en JSON, Front End consumidor y autenticación JWT."""

    def setUp(self):
        call_command('poblar_datos')
        self.client_api = APIClient()
        self.faena = TipoFaena.objects.first()
        self.maquinaria = Maquinaria.objects.first()

    def test_crud_completo_maquinaria_json(self):
        # 1. READ (GET lista)
        res_list = self.client_api.get(reverse('api_maquinarias_list_create'))
        self.assertEqual(res_list.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(res_list.json()), 8)

        # 2. CREATE (POST)
        payload_nuevo = {
            'codigo': 'API-999',
            'nombre': 'Compresor Portátil 185 CFM',
            'marca': 'Atlas Copco',
            'modelo': 'XAS 185',
            'tipo_faena': self.faena.id,
            'potencia_hp': 49,
            'tarifa_diaria': 75000,
            'garantia': 250000,
            'unidades_disponibles': 2,
            'estado': 'DISPONIBLE',
            'descripcion': 'Compresor de aire para herramientas neumáticas.',
            'activo': True,
        }
        res_create = self.client_api.post(
            reverse('api_maquinarias_list_create'),
            payload_nuevo,
            format='json',
        )
        self.assertEqual(res_create.status_code, status.HTTP_201_CREATED)
        creado = res_create.json()
        self.assertEqual(creado['codigo'], 'API-999')
        nuevo_id = creado['id']

        # READ detalle (GET /api/maquinarias/<id>/)
        res_detail = self.client_api.get(reverse('api_maquinaria_detail', args=[nuevo_id]))
        self.assertEqual(res_detail.status_code, status.HTTP_200_OK)
        self.assertEqual(res_detail.json()['nombre'], 'Compresor Portátil 185 CFM')

        # 3. UPDATE (PUT y PATCH)
        payload_nuevo['tarifa_diaria'] = 82000
        payload_nuevo['estado'] = 'MANTENIMIENTO'
        res_put = self.client_api.put(
            reverse('api_maquinaria_detail', args=[nuevo_id]),
            payload_nuevo,
            format='json',
        )
        self.assertEqual(res_put.status_code, status.HTTP_200_OK)
        self.assertEqual(res_put.json()['tarifa_diaria'], '82000')
        self.assertEqual(res_put.json()['estado'], 'MANTENIMIENTO')

        res_patch = self.client_api.patch(
            reverse('api_maquinaria_detail', args=[nuevo_id]),
            {'unidades_disponibles': 5},
            format='json',
        )
        self.assertEqual(res_patch.status_code, status.HTTP_200_OK)
        self.assertEqual(res_patch.json()['unidades_disponibles'], 5)

        # 4. DELETE
        res_delete = self.client_api.delete(reverse('api_maquinaria_detail', args=[nuevo_id]))
        self.assertEqual(res_delete.status_code, status.HTTP_200_OK)
        self.assertFalse(Maquinaria.objects.filter(id=nuevo_id).exists())

    def test_endpoints_jwt_obtain_y_refresh(self):
        # Obtener par de tokens con usuario sin privilegios
        res_token = self.client_api.post(
            reverse('token_obtain_pair'),
            {'username': 'operador_limitado', 'password': 'operador123'},
            format='json',
        )
        self.assertEqual(res_token.status_code, status.HTTP_200_OK)
        tokens = res_token.json()
        self.assertIn('access', tokens)
        self.assertIn('refresh', tokens)

        # Refrescar access token
        res_refresh = self.client_api.post(
            reverse('token_refresh'),
            {'refresh': tokens['refresh']},
            format='json',
        )
        self.assertEqual(res_refresh.status_code, status.HTTP_200_OK)
        self.assertIn('access', res_refresh.json())

        # Credenciales inválidas deben ser rechazadas con 401
        res_bad = self.client_api.post(
            reverse('token_obtain_pair'),
            {'username': 'operador_limitado', 'password': 'incorrecta'},
            format='json',
        )
        self.assertEqual(res_bad.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_comportamiento_con_decorador_is_authenticated_en_revision(self):
        """Simula activar IsAuthenticated (Punto 4.2/4.3) y valida denegación 401 sin token."""
        from . import views

        permisos_originales = views.api_maquinarias_list_create.cls.permission_classes
        views.api_maquinarias_list_create.cls.permission_classes = [IsAuthenticated]
        try:
            # 1. Sin token -> 401 Unauthorized (deniega solicitudes no autorizadas)
            self.client_api.credentials()
            res_sin_token = self.client_api.get(reverse('api_maquinarias_list_create'))
            self.assertEqual(res_sin_token.status_code, status.HTTP_401_UNAUTHORIZED)

            # 2. Con Bearer token válido -> 200 OK
            res_token = self.client_api.post(
                reverse('token_obtain_pair'),
                {'username': 'admin', 'password': 'admin123'},
                format='json',
            )
            access = res_token.json()['access']
            self.client_api.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
            res_con_token = self.client_api.get(reverse('api_maquinarias_list_create'))
            self.assertEqual(res_con_token.status_code, status.HTTP_200_OK)
        finally:
            views.api_maquinarias_list_create.cls.permission_classes = permisos_originales

    def test_frontend_api_renderiza_correctamente(self):
        response = self.client.get(reverse('frontend_api'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '/api/maquinarias/')
        self.assertContains(response, '/api/token/')
