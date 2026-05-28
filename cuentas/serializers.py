from rest_framework import serializers
from .models import Categoria, MetodoPago, Gasto, AbonoPrestamo, Ingreso
from django.db.models import Sum
from decimal import Decimal
from django.utils import timezone

class CategoriaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Categoria
        fields = '__all__'

class MetodoPagoSerializer(serializers.ModelSerializer):
    deuda_total = serializers.ReadOnlyField()
    class Meta:
        model = MetodoPago
        fields = '__all__'

class AbonoPrestamoSerializer(serializers.ModelSerializer):
    class Meta:
        model = AbonoPrestamo
        fields = '__all__'

class GastoSerializer(serializers.ModelSerializer):
    # Campos calculados que no están en la DB pero la IA o el Front necesitan
    fecha = serializers.DateTimeField(read_only=True, format="%Y-%m-%d %H:%M:%S")
    metodo_pago_nombre = serializers.ReadOnlyField(source='metodo_pago.nombre')
    categoria_nombre = serializers.ReadOnlyField(source='categoria.nombre')
    saldo_pendiente_familiar = serializers.SerializerMethodField()
    cuota_mensual_msi = serializers.SerializerMethodField()
    progreso_msi = serializers.SerializerMethodField()  

    class Meta:
        model = Gasto
        fields = '__all__'

    def get_saldo_pendiente_familiar(self, obj):
        if obj.es_prestamo_familiar:
            total_abonado = obj.abonos.aggregate(Sum('monto_abonado'))['monto_abonado__sum'] or 0
            return obj.monto_total - total_abonado
        return 0

    def get_cuota_mensual_msi(self, obj):
        if obj.es_msi and obj.meses_totales > 0:
            return round(obj.monto_total / obj.meses_totales, 2)
        return obj.monto_total

    def get_progreso_msi(self, obj):
        if obj.es_msi and obj.meses_totales > 0:
            # Calculamos el porcentaje
            return (obj.meses_pagados / obj.meses_totales) * 100
        return 0
    def validate(self, data):
        # Obtenemos los valores actuales del objeto si estamos editando
        # o los nuevos valores que vienen en el request
        meses_pagados = data.get('meses_pagados', self.instance.meses_pagados if self.instance else 0)
        meses_totales = data.get('meses_totales', self.instance.meses_totales if self.instance else 1)
        es_msi = data.get('es_msi', self.instance.es_msi if self.instance else False)

        # LÓGICA AUTOMÁTICA:
        # Si es MSI y los meses pagados alcanzan o superan los totales
        if es_msi and meses_pagados >= meses_totales:
            data['pagado'] = True
        
        # Si por alguna razón bajan los meses pagados (corrección), quitar el pagado
        elif es_msi and meses_pagados < meses_totales:
            data['pagado'] = False

        return data

from rest_framework import serializers
from .models import Ingreso
from django.utils import timezone

class IngresoSerializer(serializers.ModelSerializer):
    # Campos calculados para análisis financiero
    rendimiento_mensual_estimado = serializers.SerializerMethodField()
    rendimiento_diario_estimado = serializers.SerializerMethodField()
    esta_invertido = serializers.SerializerMethodField()

    extra_kwargs = {
            'fuente': {'required': False},
            'donde_esta': {'required': False},
            'fecha_ingreso': {'required': False},
        }

    class Meta:
        model = Ingreso
        fields = '__all__'

    def get_rendimiento_mensual_estimado(self, obj):
        """Calcula cuánto genera este ingreso al mes según el rendimiento anual."""
        if obj.rendimiento_anual_esperado > 0:
            # (Monto * (Porcentaje / 100)) / 12 meses
            mensual = (obj.monto * (obj.rendimiento_anual_esperado / Decimal('100'))) / Decimal('12')
            return round(mensual, 2)
        return 0

    def get_rendimiento_diario_estimado(self, obj):
        """Calcula la ganancia diaria (útil para apps como Nu o Cetes)."""
        if obj.rendimiento_anual_esperado > 0:
            # (Monto * (Porcentaje / 100)) / 365 días
            diario = (obj.monto * (obj.rendimiento_anual_esperado / Decimal('100'))) / Decimal('365')
            return round(diario, 2)
        return 0

    def get_esta_invertido(self, obj):
        """Devuelve True si el dinero está en una cuenta que genera rendimientos."""
        # Consideramos invertido si tiene un rendimiento mayor a 0
        return obj.rendimiento_anual_esperado > 0   