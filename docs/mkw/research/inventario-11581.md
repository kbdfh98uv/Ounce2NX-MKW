# Inventario combinado de shaders de MKW 1.8.0

> [!NOTE]
> **Registro histórico — proyecto discontinuado (2026-12-27).** Este documento conserva la evidencia y las limitaciones de su momento; las tareas pendientes no son planes activos. Véase el [estado final del proyecto](../final-status.md).

**Estado experimental.** El paquete con la traducción de direcciones indirectas activada tiene 11.551 de 11.581 claves y conserva 30 fallos de cómputo. Las 9.595 combinaciones gráficas tienen todas sus etapas. El control de cobertura completa sigue pendiente. La última evidencia física corresponde al noveno arranque.

## Procedencia y validación

El lector de la actualización 917504 recorrió 206.202 archivos sin informar errores. Los 106 archivos con claves convencionales coincidieron en ruta y tamaño con el listado de RomFS. Se combinaron las 8.340 claves de la primera extracción, que incluye MAIN, con los resultados de otros 91 archivos de efectos e interfaz. La nueva extracción trae 3.136 claves de efectos y 105 de interfaz. También conserva combinaciones de etapas de los archivos que repiten claves.

La extracción adicional pasó la verificación de CRC. Se comprobaron los límites y la continuidad de cada bloque, el tamaño declarado por el control, la etapa, la clave recalculada, la procedencia y las referencias de los programas. No hubo claves repetidas entre los dos inventarios. Con los mismos 19 archivos iniciales y MAIN, el extractor de `3c3fdbf` encontró 8.298 claves. La diferencia de 42 con el lector actual se desglosa en 36 de NDSR y seis de SEAD. Esto explica la diferencia numérica con las 11.539 del [inventario histórico](local-inventory-180.md). El recuento por sí solo no garantiza que se hayan encontrado todos los shaders que el juego puede pedir en ejecución.

| Etapa | Claves nuevas compiladas | Inventario combinado | En el paquete |
| --- | ---: | ---: | ---: |
| Vértices | 1.905 | 3.550 | 3.550 |
| Píxeles | 1.224 | 7.303 | 7.303 |
| Cómputo | 112 | 728 | 698 |
| Total | 3.241 | 11.581 | 11.551 |

Se recompilaron los conjuntos por separado y se exigió igualdad de los registros compartidos antes de unirlos. Se verificó cada DKSH y se reconstruyó su registro con la reflexión. De las 8.308 entradas originales, 8.307 permanecen idénticas y una cambió por la fuente JIS1. El paquete experimental ocupa 83.609.744 bytes, con SHA-256 `788106a497cab2f7b200b707f0f47c4c6fec1c4970fdf1744111ac3bcb4127bb`. La primera cola requiere 16 MiB de espacio temporal según la herramienta. No se omitieron ni descartaron enlaces en el empaquetado. Quedan por comprobar los recursos entregados en ejecución.

El paquete anterior de 11.549 entradas ocupaba 83.590.976 bytes y tenía 9.594 de 9.595 combinaciones. La vía nueva para GlobalMemory exige optar por ella al traducir. Sin esa opción siguen faltando las dos claves correspondientes.

## Ajuste de compilación de Drive

UAM `cb4b40da7dfd5490` devolvía `-4` al compilar un shader de píxeles de DrivePassShaderDefault. Al limitarlo a 200 registros compiló el mismo GLSL en tres ejecuciones con un DKSH idéntico y un espacio temporal por grupo de 32 hilos de `0xd800` bytes. Con 192 necesitaba `0xdc00`. Con 204 volvió a fallar. Se adoptó el límite de 200 únicamente para esa clave de la versión 917504.

El constructor lee [shader-maxregs.txt](../../../games/mario-kart-world/versions/917504/shader-maxregs.txt) al seleccionar el perfil. La opción explícita `--maxregs` prevalece por clave. El límite ya forma parte de la caché de compilación y del agrupamiento de fuentes idénticas. La compilación individual desde cero y el paquete combinado con el perfil automático coincidieron con las salidas del ajuste manual. La huella de game.ini se mantuvo. El cambio no modifica el runtime ni los hilos.

## Validación y límites

- [NDSR y HMMA](shaders/ndsr-hmma-validation.md). Los 30 desbordes se reprodujeron con UAM. Los 30 candidatos experimentales recompilados coincidieron byte a byte con los anteriores. Las comprobaciones de la operación matricial y de las 6.336 llamadas no certifican el despacho completo en Maxwell. Siguen fuera del paquete.
- [GlobalMemory](shaders/ventanas-y-mesh.md). Las etapas de vértices de gsys y cómputo de agl compilan con la tabla de rangos. Se ejercitaron con datos sintéticos y GLSL en llvmpipe. El paquete usa una cabecera que requiere el runtime nuevo.
- [Fuente JIS1](shaders/jis1-pool.md). Tres combinaciones usan el fragmento corregido. La carga del banco 3 se conserva en GPU. Falta observar los glifos en pantalla.
- [Task y mesh](shaders/ventanas-y-mesh.md#task-y-mesh). Se comprobaron 19 claves mesh y siete task por separado. Siguen sin habilitarse en el juego.

La auditoría de ExeFS verificó los 15 segmentos y las 19 instrucciones originales del perfil. La receta de `game.ini` conserva su huella. El listado de RomFS menciona el marcador de la versión 180, pero aquí solo se dispone de recursos seleccionados. No se completó la verificación conjunta de identidad de la carpeta RomFS, ni se probó el primer fotograma, la presión de memoria o el máximo simultáneo de hilos en hardware.

## Repetición

Usar el [procedimiento de compilación privada](../../../games/mario-kart-world/README.md) con el perfil y los datos de la versión 917504. Para reproducir la variante experimental, añadir `--host` con el archivo descrito en la [prueba de direcciones](shaders/ventanas-y-mesh.md) y `--hmma-candidates`. El resultado ordinario sigue devolviendo error por los 30 desbordes. Conservar el inventario completo y los informes de fallos. La prueba de cobertura debe utilizar el inventario de extracción original, incluidas las claves ausentes del paquete. El registro del compilador es una referencia de procedencia y su falta de advertencias no acredita cobertura.

Las pruebas de perfil y de precedencia del ajuste se ejecutan sin datos del juego con `python3 -I tests/shaders/test_shpack_push.py`.
