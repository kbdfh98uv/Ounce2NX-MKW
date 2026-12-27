# Mario Kart World 1.8.0 en Switch V1, arranque doce

> [!NOTE]
> **Registro histórico — proyecto discontinuado (2026-12-27).** Este documento conserva la evidencia y las limitaciones de su momento; las tareas pendientes no son planes activos. Véase el [estado final del proyecto](../final-status.md).

**Primer fotograma del juego confirmado por lectura de la textura en la consola.** La Switch registró al menos 256 presentaciones de NVN. Después se agotó la memoria física disponible para el proceso. El registro permite comprobar que la imagen cambió, pero no identifica la escena ni demuestra que se haya llegado al menú o a una carrera.

**Informe posterior:** el [registro de memoria del 22 de diciembre](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/e9734ec7ae29da9b727db8ec9f679a2b2402acfb/docs/mkw/research/memoria-2026-12-22.md) documenta cinco registros y una última ejecución con 272 presentaciones y pantalla de carga observada por el dueño, seguida de un fallo de memoria del controlador gráfico. Las correcciones posteriores no se probaron en consola. El proyecto se discontinuó sin verificar el menú ni una carrera.

## Qué se ejecutó

El runtime `9fddbf3161f29069` verificó la actualización 917504, cinco módulos, 23 parches y 205 palabras auxiliares del [perfil del arranque doce](boot-11.md). La RomFS se montó en seis partes. Se abrió un paquete con 11.581 shaders. La consola informó firmware 23.6.0, modo dock, CPU a 1.020 MHz, GPU a 768 MHz y memoria a 1.600 MHz al inicio. El runtime dejó las frecuencias bajo control del sistema. La cadena de presentación tenía tres imágenes de 1280 × 720, sin superposición ni captura de video. El recorte comunicado por el juego no establece la resolución interna de cada pasada.

## Cómo se comprobó la imagen

El fondo negro inicial lo dibuja el runtime. La muestra de interés viene de la textura de la ventana del juego. En [nvn_dk.c](../../../src/runtime/nvn_dk.c), `probe_record` copia una cuadrícula de 32 × 18 desde esa textura. Tras la señal de la GPU, `probe_read` descarta las posiciones sin escribir y compara los canales RGB. El color de la barra de estado queda fuera de esta medición.

| Presentación | Textura | Dibujos de color registrados | Muestras válidas | RGB distinto del primero | RGB distinto de negro |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 447 | 576 | 572 | 532 |
| 2 | 2 | 1 | 576 | 571 | 532 |
| 3 | 3 | 1 | 576 | 572 | 531 |
| 60 | 3 | 20 | 576 | 574 | 527 |

La primera copia ocurrió a los 140.624 ms de actividad. La copia 256 figura a los 157.495 ms, con cero errores de deko3d acumulados. El runtime imprime las tres primeras copias y luego las potencias de dos. Son 255 intervalos en 16,871 segundos. Esa ventana incluye esperas de memoria y no mide la velocidad de una carrera.

En el envío 1.024, la cola 1 contabilizó 3.534 dibujos y cero omitidos en su contador. Hay advertencias independientes que afectan al resultado visual. Quince identificadores de pool registraron un rechazo por falta de margen. Cinco ya lo habían registrado antes de la primera presentación. Una textura recibió una imagen blanca de sustitución y varios buffers del pool 20 usaron almacenamiento de sustitución. La imagen puede estar incompleta.

Las 25 claves distintas guardadas en el registro de shaders aparecen en el inventario local, 13 de vértices y 12 de fragmentos. El contador periódico de 16 cargas informó cero ausencias y cero excesos del límite de memoria temporal hasta ese punto. Esta ejecución no acredita los 30 NDSR, Mesh ni Task.

## Por qué se detuvo

- No se repitió el acceso nulo de la cámara de [la ejecución anterior](boot-11.md). Se observaron hasta 91 de 96 hilos en 22 muestras. Hubo 94 creaciones y 93 inicios, sin errores registrados en esas operaciones.
- Entre las presentaciones 64 y 256 hubo cuatro intentos fallidos de asignar el mismo rango de 44.920 KiB mediante `MapPhysicalMemory` en `SDK+0x1a4568`. El resultado fue `0x10801`. Son reintentos del mismo rango. La consola siguió presentando imágenes.
- El proceso terminó con 3.284 MiB usados sobre 3.285 MiB. El indicador de memoria libre, truncado a MiB, marcó cero. Quedaban 25.200 KiB del presupuesto independiente de recursos del kernel. La recuperación devolvió 244 MiB acumulados en 140 pasadas. La cobertura de bloques de asignación diferida, 2.564 MiB, es una cota superior que incluye huecos.
- Fallaron ocho asignaciones diferidas. La primera excepción registrada fue una escritura de cuatro bytes en `MAIN+0x52be8c`, dentro de la función que empieza en `MAIN+0x52ba60`, con retorno a `MAIN+0x26b0cb8`. La base proviene del campo `+0x320` y el índice con signo de `+0x348`. La dirección calculada con `x17 + 4 × x18` coincide con FAR, a desplazamiento `0xfb68` del primer bloque de 64 KiB rechazado con `0x10801`. La solicitud de 44.920 KiB se refiere a otro rango.
- Se verificaron la identidad y el segmento de texto del MAIN privado. Un ensayo ARM64 con sus cuatro instrucciones y estado sintético reprodujo el PC, FAR y tamaño de escritura al faltar ese bloque. Con el bloque presente o asignado durante el fallo, solo se modificaron los cuatro bytes previstos. No se ha modificado la instrucción del juego.

## Qué se corrigió después de la prueba

El informe de memoria agrupaba como externos todos los bloques ajenos a los primeros ocho pools grandes que encontraba. En esta consola omitió, entre otros, los pools 64, 472, 1778, 1780 y 1782. De ahí que el 60 % de páginas en cero de una muestra atribuida a 2.530 MiB no permita concluir que se pueda liberar esa memoria. La recuperación ya protegía todos los pools. Su última exploración omitió 30.549 bloques protegidos, examinó 10.489 y encontró 9 MiB de páginas en cero, menos de 1 MiB en secuencias de cuatro páginas o más.

El [cambio de diagnóstico](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/178222c) cuenta una sola vez cada bloque cubierto por cualquier pool o ventana compartida. Detalla hasta ocho pools por cobertura y registra el denominador de cada muestra. El [ensayo con el ejecutable ARM64 enlazado](../../../tests/cpu/verify_mkw_pressure.py) comprueba superposiciones, ventanas compartidas, límites, reservas sin usar y lecturas desactivadas. De 18 MiB sintéticos, 13 quedaron protegidos y 5 fuera. El cambio conserva las políticas de asignación y recuperación. **La falta de RAM sigue abierta.**

El siguiente punto a aislar es el salto de 1.322 a 2.102 MiB de cobertura entre los informes de los pools 1773 y 1786. Los pools físicos 1778, 1780 y 1782 de ese intervalo suman 774,5 MiB de capacidad declarada. El mismo intervalo ya había aumentado de 1.316 a 2.113 MiB en el arranque once. Esta repetición justifica medir qué operaciones crean el respaldo y qué regiones siguen en uso. Por sí sola no demuestra que esas reservas estén libres ni que causaran la parada. Cualquier reducción debe preservar los alias, los datos en uso y la sincronización entre CPU y GPU.

## Comprobación local

Desde la raíz del repositorio se puede analizar un registro privado sin subirlo.

```sh
python -I games/mario-kart-world/tools/inspect_boot.py last.log
```

El [verificador](../../../games/mario-kart-world/tools/inspect_boot.py) cruza número de presentación y textura, dibujos, las 576 muestras y variación de color. Solo considera las copias registradas antes de la primera excepción. Un resultado `first_frame` vacío indica evidencia insuficiente. En los registros privados del once y el doce devolvió respectivamente un valor vacío y la presentación 1. Las [pruebas sintéticas](../../../tests/profile/test_mkw_inspect_boot.py) cubren copias incompletas, colores uniformes, datos de distintas imágenes y registros concatenados.

Pasaron las 143 pruebas locales del perfil, los controles de archivos públicos y código auxiliar, la compilación AArch64 del runtime y los ensayos del ejecutable enlazado de memoria, RomFS, NVN y VP9. Este diagnóstico no requiere cambiar el NSP, el perfil, los shaders ni las partes de RomFS para interpretar el arranque doce.
