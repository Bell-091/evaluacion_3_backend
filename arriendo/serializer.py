from rest_framework import serializers
from .models import TipoFaena, Maquinaria


class TipoFaenaSerializer(serializers.ModelSerializer):
    """Serializador JSON para la entidad de clasificación TipoFaena."""

    class Meta:
        model = TipoFaena
        fields = [
            'id',
            'nombre',
            'descripcion',
            'icono_bootstrap',
            'fecha_creacion',
        ]
        read_only_fields = ['id', 'fecha_creacion']


class MaquinariaSerializer(serializers.ModelSerializer):
    """Serializador JSON para operaciones CRUD sobre la entidad Maquinaria."""

    tipo_faena_nombre = serializers.ReadOnlyField(source='tipo_faena.nombre')
    estado_display = serializers.ReadOnlyField(source='get_estado_display')

    class Meta:
        model = Maquinaria
        fields = [
            'id',
            'codigo',
            'nombre',
            'marca',
            'modelo',
            'tipo_faena',
            'tipo_faena_nombre',
            'potencia_hp',
            'tarifa_diaria',
            'garantia',
            'unidades_disponibles',
            'estado',
            'estado_display',
            'imagen',
            'descripcion',
            'activo',
            'fecha_ingreso',
        ]
        read_only_fields = ['id', 'fecha_ingreso']
