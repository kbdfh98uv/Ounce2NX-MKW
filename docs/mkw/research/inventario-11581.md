# Inventario combinado de shaders de MKW 1.8.0

**Estado experimental.** El paquete de diagnóstico conserva 32 fallos y una textura sin enlazar. La compilación del conjunto devuelve código 1. El inventario gráfico completo sigue siendo un requisito pendiente del décimo arranque. La última evidencia física corresponde al noveno.

## Procedencia y validación

El lector de la actualización 917504 recorrió 206.202 archivos sin informar errores. Los 106 archivos con claves convencionales coincidieron en ruta y tamaño con el listado de RomFS. Se combinaron las 8.340 claves de la primera extracción, que incluye MAIN, con los resultados de otros 91 archivos de efectos e interfaz. La nueva extracción trae 3.136 claves de efectos y 105 de interfaz. También conserva combinaciones de etapas de los archivos que repiten claves.

La extracción adicional pasó la verificación de CRC. Se comprobaron los límites y la continuidad de cada bloque, el tamaño declarado por el control, la etapa, la clave recalculada, la procedencia y las referencias de los programas. No hubo claves repetidas entre los dos inventarios. Con los mismos 19 archivos iniciales y MAIN, el extractor de `3c3fdbf` encontró 8.298 claves. La diferencia de 42 con el lector actual se desglosa en 36 de NDSR y seis de SEAD. Esto explica la diferencia numérica con las 11.539 del [inventario histórico](local-inventory-180.md). El recuento por sí solo no garantiza que se hayan encontrado todos los shaders que el juego puede pedir en ejecución.

| Etapa | Claves nuevas compiladas | Inventario combinado | En el paquete |
| --- | ---: | ---: | ---: |
| Vértices | 1.905 | 3.550 | 3.549 |
| Píxeles | 1.224 | 7.303 | 7.303 |
| Cómputo | 112 | 728 | 697 |
| Total | 3.241 | 11.581 | 11.549 |

Se verificó el DKSH de cada entrada y se reconstruyó su registro con los metadatos del compilador. Los 8.308 registros preexistentes se conservaron byte por byte. El paquete ocupa 83.590.976 bytes y la primera cola requiere 16 MiB de espacio temporal según la herramienta. Las 2.044 combinaciones gráficas adicionales tienen presentes todas sus claves. En total, 9.594 de 9.595 combinaciones las tienen. Esta comprobación no ejecuta las etapas ni verifica los recursos que les entregará la consola.

## Ajuste de compilación de Drive

UAM `cb4b40da7dfd5490` devolvía `-4` al compilar un shader de píxeles de DrivePassShaderDefault. Al limitarlo a 200 registros compiló el mismo GLSL en tres ejecuciones con un DKSH idéntico y un espacio temporal por grupo de 32 hilos de `0xd800` bytes. Con 192 necesitaba `0xdc00`. Con 204 volvió a fallar. Se adoptó el límite de 200 únicamente para esa clave de la versión 917504.

El constructor lee [shader-maxregs.txt](../../../games/mario-kart-world/versions/917504/shader-maxregs.txt) al seleccionar el perfil. La opción explícita `--maxregs` prevalece por clave. El límite ya forma parte de la caché de compilación y del agrupamiento de fuentes idénticas. La compilación individual desde cero y el paquete combinado con el perfil automático coincidieron con las salidas del ajuste manual. La huella de game.ini se mantuvo. El cambio no modifica el runtime ni los hilos.

## Qué sigue abierto

- 30 shaders de cómputo NDSR superan el límite de temporales de TGSI. Los candidatos de compactación HMMA siguen aislados hasta demostrar equivalencia. No se agregaron al paquete.
- Dos accesos GlobalMemory, uno de vértices en gsys y otro de cómputo en agl, requieren una representación segura de direcciones en el runtime. El primero deja una combinación gráfica incompleta.
- La fuente JIS1 usa una textura en el banco constante 3 que el empaquetador omite. Tres combinaciones gráficas citan ese shader. Contar su DKSH como compilado no implica que la textura esté enlazada.
- Las etapas mesh y task se analizan aparte. El primer fotograma, la presión de memoria y el máximo simultáneo de hilos siguen pendientes en hardware.

## Repetición

Usar el [procedimiento de compilación privada](../../../games/mario-kart-world/README.md) con el perfil y los datos de la versión 917504. Conservar el inventario completo y los informes de fallos. La prueba de cobertura debe utilizar el inventario de extracción original, incluidas las claves ausentes del paquete. El registro del compilador es una referencia de procedencia y su falta de advertencias no acredita cobertura.

Las pruebas de perfil y de precedencia del ajuste se ejecutan sin datos del juego con `python3 -I tests/shaders/test_shpack_push.py`.
