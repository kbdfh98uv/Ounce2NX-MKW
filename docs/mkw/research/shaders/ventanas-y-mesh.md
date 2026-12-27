# Direcciones indirectas y etapas mesh en MKW 917504

> [!NOTE]
> **Registro histórico — proyecto discontinuado (2026-12-27).** Este documento conserva la evidencia y las limitaciones de su momento; las tareas pendientes no son planes activos. Véase el [estado final del proyecto](../../final-status.md).

Se recompilaron las etapas convencionales y se contrastaron las entradas con la reflexión, el DKSH y las combinaciones del inventario privado. El resultado experimental figura en el [informe de cobertura](../inventario-11581.md). La activación de mesh en el juego sigue cerrada. Ninguna prueba de esta página mide el primer fotograma en GM20B.

## GlobalMemory

La etapa de vértices de gsys carga una dirección de 64 bits por vértice desde el primer búfer de almacenamiento. Escribe cinco palabras en el destino, con valor 1 en la segunda y 0 en las demás. La etapa de cómputo de agl obtiene la base en las palabras 14 y 15 del primer búfer, le suma un desplazamiento y lee una palabra. La indirección depende del contenido del búfer en el momento de ejecución.

Se revisó el antecedente de Ounce2NX `472bae88f3b8`, en `src/runtime/nvn_dk.c`, `include/o2n/nvn_pack.h` y `GlobalToStorage.cs`. El traductor local usa un contrato propio. Se activa exclusivamente al pasar un archivo JSON con `{"QueryHostRawWindow":true}` mediante `--host` a `o2n_shbuild.py`. Las compilaciones normales mantienen esa opción desactivada.

| Elemento | Contrato de la versión 1 |
| --- | --- |
| Reflexión | `raw_window_abi=1`, banco 255, desplazamientos 0 a 3, cuatro enlaces distintos y el búfer de origen |
| Paquete | Cabecera `O2NSHPK2` en cada parte que necesita esta vía, bit `0x02` en sus entradas especiales. Las otras partes conservan `O2NSHPK1`. El runtime anterior rechaza la parte nueva. |
| Posiciones 128 y 129 | Tabla de 8.192 filas de 32 bytes y palabra de fallo. Fila 0 vacía, filas sin usar con inicio máximo. |
| Posiciones 130 y 131 | Dos ventanas de dirección GPU. La suma de la dirección invitada y el desplazamiento de 64 bits selecciona la ventana y el desplazamiento en bytes. |
| Etapas | Vértices y cómputo. El cómputo exige como máximo 8.192 bytes de scratch por warp para usar la cola normal. Los dos módulos probados usan 2.048. |

El runtime incluye direcciones GPU residentes y sus equivalentes CPU. Los bloques parciales se recortan a las ventanas que realmente respaldan. Excluye memoria virtual, recuperada, de código, física sin mapeo ordinario o sin acceso GPU. Rechaza intervalos ambiguos, más de 8.191 filas útiles y destinos que excedan las dos ventanas. El shader busca cada palabra de 32 bits, exige alineación y comprueba también su último byte. Ante un fallo registra el bit 0 mediante una operación atómica. No escribe ese destino y una lectura fallida devuelve cero. El fallo es visible al retirar el trabajo y bloquea el uso posterior de esta vía. No se revierte el trabajo ya emitido.

La cola obtiene una instantánea al primer uso en cada lista. Puede mantener tres páginas de 260 KiB por cola y usa unos 256 KiB temporales para ordenar el mapa. Las páginas se asignan bajo demanda. Se exige la señal de fin de la GPU antes de reutilizar una página. Si las tres están ocupadas, la cola informa un error. El límite y el coste real necesitan medición. También quedan por validar el tiempo de vida de los recursos del juego, los índices dinámicos en el búfer de origen y el comportamiento de las cachés. La comprobación de mapeo y tamaño mínimo del origen no demuestra que todo índice calculado en GPU sea válido.

## Pruebas de direcciones

- El binario ARM64 enlazado pasó la lectura de ambas cabeceras, 768 máscaras de programa y casos con bloques completos, parciales, solapados, dos ventanas y huecos. Las pruebas C ejercitan rechazo por capacidad, desbordes y colisiones, fallos de asignación y envío, esperas pendientes, retirada y reutilización de páginas.
- Con la tabla generada en C, cada función de carga y escritura pasó 8.197 aciertos y 12 fallos individuales en llvmpipe. La comparación incluyó las funciones emitidas para los dos shaders reales.
- Los dos programas GLSL completos se ejecutaron con una textura y búferes sintéticos. Pasaron tres dibujos de vértices y 24 despachos de cómputo. Se cotejaron todos los búferes, el cruce de 4 GiB, el último registro de una ventana, direcciones ausentes y desalineadas, una lista llena y valores finitos, infinitos y NaN.

## Task y mesh

El censo de Drive coincide con la captura en las 54 apariciones de 19 claves mesh y siete task. Se comprobaron 22 combinaciones distintas. UAM compiló 36 módulos con hasta 23.296 bytes de memoria compartida. Las 16 entradas de fragmento recompiladas coinciden con las del paquete convencional experimental.

En llvmpipe, el diagnóstico modela los votos de 32 invocaciones porque los subgrupos del anfitrión pueden ser más estrechos. Se corrigió la aceptación de 16 triángulos donde se esperaban 64. También se distinguió la reserva compartida interna de 128 bytes de un payload externo en las etapas directas. Estos cambios del diagnóstico no alteran los módulos compilados para Switch.

| Prueba | Casos que pasaron | Alcance |
| --- | ---: | --- |
| Task y compactación | 42 | Siete etapas con seis entradas, orden, carga útil, almacenamiento y argumentos |
| Task con mesh y dibujo indirecto | 78 | Cinco variantes de curvas, seis de cuadrícula y dos de segmentos que caducan |
| Mesh directo | 18 | Seis etapas con tres tamaños, conteos y límites de índices |

En las dos variantes de segmentos se verifica la rama que actualiza el historial y expira los segmentos antes del primer voto. Se exige un dibujo vacío y que no se toquen vértices, primitivas ni índices. Queda pendiente validar geometría no vacía en esas dos variantes. Las otras once comprueban también datos de geometría. Los casos sintéticos no certifican la selección real de programas, la visibilidad entre etapas ni la rasterización en la consola.

## Reproducción privada

Usar Linux con EGL y OpenGL 4.5 por software, Python con `moderngl` para los dos programas completos, el traductor actualizado y UAM del repositorio. `WORK` contiene la compilación con la opción experimental y `EXTRACT` el censo de la extracción. `DRIVE` apunta al archivo de Drive de esta versión. Usar directorios privados fuera del repositorio.

```sh
cc -std=c11 -Iinclude src/common/nvn_raw.c tests/shaders/raw_map.c -o "$TMP/raw-map"
"$TMP/raw-map" "$TMP/table.bin"
python3 -I tests/shaders/verify_raw_window_gl.py --xlate "$XLATE" \
  --table "$TMP/table.bin" --glsl "$WORK/glsl"
python3 -I games/mario-kart-world/tools/mkw_raw_window_probe.py \
  "$WORK/glsl" --table "$TMP/table.bin"
python3 -I tools/shaders/o2n_mesh_real.py prepare "$DRIVE" "$TMP/capture"
python3 -I tools/shaders/o2n_mesh_real.py translate "$TMP/capture" "$TMP/mesh" --xlate "$XLATE"
python3 -I games/mario-kart-world/tools/mkw_mesh_probe.py \
  "$TMP/capture" "$TMP/mesh" "$EXTRACT/census.tsv" \
  --uam "$PWD/external/bin/o2n-uam" --gl --conventional-pack "$PACK"
```

Los diagnósticos fijan las huellas de las traducciones revisadas. Una salida nueva exige revisar la diferencia. Las comprobaciones no escriben un permiso de activación.
