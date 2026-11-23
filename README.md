# Radar de Medicamentos · historial de las fuentes oficiales

Cada lunes, un proceso automático baja las fuentes oficiales que usa el [Radar de Medicamentos](https://datos.sinergistica.com/medicamentos/tablero), guarda la versión en este repositorio y escribe qué cambió frente a la semana anterior. Cada versión queda en Git: cualquiera puede ver qué publicó el Estado, cuándo y cómo cambió.

**Lo de esta semana:** [`cambios/ESTA-SEMANA.md`](cambios/ESTA-SEMANA.md) · **todo el historial:** [`cambios/registro.csv`](cambios/registro.csv) · **para máquinas:** [`cambios/recientes.json`](cambios/recientes.json)

## Qué se guarda

| Fuente | Entidad | Qué queda en Git |
|---|---|---|
| [Precio máximo de venta por presentación comercial](https://www.datos.gov.co/d/nauz-qkjw) | MinSalud · CNPMDM | La tabla completa, ordenada por CUM y mercado relevante (`fuentes/pmv/pmv.csv`) |
| [Consulta pública de precios de medicamentos](https://www.datos.gov.co/d/3he6-m866) | MinSalud · SISMED | Fecha de actualización y columnas (`fuentes/consulta_publica/meta.json`) |
| [SISMED en SISPRO](https://web.sispro.gov.co/WebPublico/Consultas/ConsultarCNPMCadenaComercializacionCircu2yPA_028_2_2.aspx) | MinSalud · SISPRO | El catálogo de archivos publicados (`fuentes/sismed/catalogo.csv`) |
| [Circulares de la CNPMDM](https://normograma.invima.gov.co/compilacion/cndic_comision_nacional_precios_medicamentos_dispositivos_medicos.html) | CNPMDM | El catálogo y los PDF de las circulares de precios y de reporte, con su huella SHA-256 (`fuentes/circulares/`) |

`fuentes/estado.json` dice cuándo se consultó cada fuente y si respondió. Si un portal no responde, se conserva la copia anterior: una caída nunca se registra como un cambio del dato.

## Qué cambia y cómo se registra

`cambios/registro.csv` tiene una fila por cambio: fecha de la captura, fecha de la captura anterior, fuente, tipo, CUM o archivo, nombre, campo, **valor anterior**, **valor nuevo**, variación porcentual y detalle.

| Tipo | Qué significa |
|---|---|
| `entra_control` / `sale_control` | Un medicamento entra o sale del listado de precio máximo |
| `sube` / `baja` | Cambia un precio máximo (institucional, comercial o final comercial) |
| `otro_dato` | Cambia otro dato del listado (nombre, cantidad, margen, circular, fecha de vigencia) |
| `archivo_nuevo` / `archivo_retirado` / `archivo_reemplazado` | SISMED publica, retira o reemplaza un archivo |
| `formato_nuevo` | SISMED publica un archivo con un nombre que no calza con los formatos conocidos: aviso de que llegó la estructura de la Circular 21 de 2026 |
| `circular_nueva` / `circular_derogada` / `documento_nuevo` / `documento_cambia` | Movimientos en el catálogo y en los PDF de las circulares |
| `fuente_actualizada` | La consulta pública de precios cambió su fecha de actualización |

En los conteos (resúmenes por tipo), toda cifra entre 1 y 4 se publica como «< 5».

## Tablas de las circulares: solo las que cuadran

Las circulares de precios vienen en PDF. `scripts/circulares.py` extrae sus tablas y **acepta una tabla solo si su número de filas cuadra con lo que declara el propio documento** (por ejemplo, «33 mercados relevantes y 4 submercados, listados en el Artículo 1» de la Circular 22 de 2026, o la numeración del 1 al último de cada tabla de la Circular 13 de 2022). Cada tabla guarda su prueba en [`circulares/pruebas_de_cuadre.json`](circulares/pruebas_de_cuadre.json): lo declarado, lo extraído, la frase del documento de donde sale la declaración y la huella del PDF. Lo que no cuadra, o lo que el documento no declara, no se publica y queda en [`circulares/pendientes.csv`](circulares/pendientes.csv) con el motivo.

## Qué no está aquí

Solo datos oficiales que el Estado ya publica sin restricción. No hay microdatos, ni cálculos propios del Radar, ni nada de los servicios con clave del Radar o de sus insumos.

## Rehacerlo

```
pip install -r requirements.txt
python scripts/actualizar.py      # captura + registro de cambios + tablas de circulares
python -m pytest -q               # pruebas
```

La línea base (primera versión) son las copias que la cadena del Radar descargó el 8 de octubre de 2026 (`scripts/importar_linea_base.py`).

## Uso de inteligencia artificial

El código de este repositorio lo escribió un modelo de lenguaje (Claude, de Anthropic) por encargo de Sinergística · Datos. La captura y el registro no usan inteligencia artificial: son reglas fijas en Python. La verificación es automática: las pruebas de `tests/` corren antes y después de cada captura y la detienen si algo no cuadra.

## Contacto

¿Ve algo que no cuadra o quiere que sigamos otra fuente? Escríbanos por WhatsApp al [+57 316 614 9797](https://wa.me/573166149797). Hagámoslo juntos.

Código bajo licencia MIT. Los datos son de las entidades que los publican.
