from django.db import models
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import transaction
from rest_framework.decorators import action
from decimal import Decimal
from rest_framework.response import Response
from rest_framework.views import status


# Create your models here.
class Categoria(models.Model):
    nombre = models.CharField(max_length=100)
    palabras_clave = models.TextField(help_text="Separa por comas: cafe,starbucks,oxxo", blank=True)

    def __str__(self): return self.nombre

class MetodoPago(models.Model):
    TIPO_CHOICES = [('TC', 'Crédito'), ('TD', 'Débito'), ('EF', 'Efectivo')]
    nombre = models.CharField(max_length=100)
    tipo = models.CharField(max_length=2, choices=TIPO_CHOICES)
    limite_credito = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    dia_corte = models.IntegerField(validators=[MinValueValidator(1), MaxValueValidator(31)], null=True, blank=True)
    clabe = models.CharField(max_length=18, null=True, blank=True)
    def __str__(self): return self.nombre

    @property
    def deuda_total(self):
        # Suma gastos normales pendientes + cuotas de MSI pendientes
        from .models import Gasto # Import local para evitar circularidad
        gastos = Gasto.objects.filter(metodo_pago=self, pagado=False)
        total = 0
        for g in gastos:
            if g.es_msi:
                # Solo sumamos lo que falta por pagar de los MSI
                cuota = g.monto_total / g.meses_totales
                total += cuota * (g.meses_totales - g.meses_pagados)
            else:
                total += g.monto_total
        return total

class Gasto(models.Model):
    descripcion = models.CharField(max_length=255)
    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT)
    metodo_pago = models.ForeignKey(MetodoPago, on_delete=models.CASCADE)
    monto_total = models.DecimalField(max_digits=10, decimal_places=2)
    fecha = models.DateTimeField(auto_now_add=True)
    es_msi = models.BooleanField(default=False)
    pagado = models.BooleanField(default=False)
    meses_totales = models.IntegerField(default=1)
    meses_pagados = models.PositiveIntegerField(default=0)
    # Si es True, es dinero que prestaste y esperas de vuelta
    es_prestamo_familiar = models.BooleanField(default=False) 
    class Meta:
        # Esto hace que, por defecto, siempre te devuelva el más reciente
        ordering = ['-fecha']

    def __str__(self): return f"{self.descripcion} - {self.monto_total}"
    @property
    def progreso_msi(self):
        if not self.es_msi or self.meses_totales == 0:
            return 0
        return int((self.meses_pagados / self.meses_totales) * 100)

    @property
    def liquidado(self):
        return self.meses_pagados >= self.meses_totales

    @action(detail=False, methods=['post'])
    def liquidar_masivo(self, request):
        metodo_id = request.data.get('metodo_pago_id')
        ingreso_id = request.data.get('ingreso_id')

        with transaction.atomic():
            tarjeta = MetodoPago.objects.get(id=metodo_id)
            ingreso = Ingreso.objects.get(id=ingreso_id)
            
            # Calculamos la deuda real en este momento
            deuda = tarjeta.deuda_total # Usando la propiedad que ya creamos
            
            if ingreso.monto < deuda:
                return Response(
                    {"error": f"Saldo insuficiente. Debes ${deuda} y tienes ${ingreso.monto}"}, 
                    status=status.HTTP_400_BAD_REQUEST
                )

            # 1. Descontar del ingreso
            ingreso.monto -= deuda
            ingreso.save()

            # 2. Marcar gastos como pagados
            gastos_pendientes = Gasto.objects.filter(metodo_pago=tarjeta, pagado=False)
            for gasto in gastos_pendientes:
                if gasto.es_msi:
                    gasto.meses_pagados += 1
                    if gasto.meses_pagados >= gasto.meses_totales:
                        gasto.pagado = True
                else:
                    gasto.pagado = True
                gasto.save()

            return Response({"status": "Liquidación completada"})

class AbonoPrestamo(models.Model):
    """Para pagos flexibles de familiares"""
    gasto = models.ForeignKey(Gasto, related_name='abonos', on_delete=models.CASCADE)
    monto_abonado = models.DecimalField(max_digits=10, decimal_places=2)
    fecha_abono = models.DateField(auto_now_add=True)

class Ingreso(models.Model):
    fuente = models.CharField(max_length=100)
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    rendimiento_anual_esperado = models.DecimalField(max_digits=5, decimal_places=2, default=0) # Ejemplo: 11.00 para 11%
    donde_esta = models.CharField(max_length=100) # Ej: Nu, Cetes, Nomina
    fecha_ingreso = models.DateField()