# NDSR en MKW 1.8.0 y validación de HMMA

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Los 30 programas de cómputo de `agl_ndsr.pck` siguen fuera de `shaders.pack`.
El informe privado de UAM registra entre 71.176 y 141.569 temporales con el
traductor original. TGSI permite 65.472. La opción `--hmma-candidates` mantiene
los errores de la compilación ordinaria y genera los candidatos por separado.
Ninguna comprobación de este documento autoriza activarlos automáticamente.

## Alcance de la comparación

El punto de partida es la función pública `GenerateHmma16816F16` de
`third_party/ryujinx-shader/src/Ryujinx.Graphics.Shader/Translation/HelperFunctionManager.cs`.
La sustitución se limita al cuerpo que reconoce la huella de
`tools/shaders/o2n_hmma_compact.py`. Las 30 fuentes privadas comparten el
mismo par de funciones original y compactada. La firma y el resto del GLSL
permanecen idénticos tras normalizar los saltos de línea.

Una operación produce una matriz de 16 por 8. Cada una de las 32 invocaciones
del warp devuelve cuatro mitades en dos palabras. Para una invocación
`lane = 4*g + t`, las filas son `g` y `g+8` y las columnas son `2*t` y
`2*t+1`. Cada resultado parte de C y acumula los 16 productos A por B en
orden creciente de K con precisión FP32. El resultado se empaqueta en FP16.
La variante compacta agrupa cuatro acumuladores en un vector y procesa dos
valores de K por iteración. Conserva las escrituras a memoria compartida y
las dos llamadas a `memoryBarrierShared()`.

El verificador reconoce 6.336 llamadas en los 30 programas. En todas las
llamadas, la invocación procede de `gl_SubGroupInvocationARB` y el índice
lineal local selecciona una región de 256 palabras por warp. En el GLSL
inspeccionado, la condición exterior procede de `allInvocationsARB` y no hay
retornos previos en `main`. Es una comprobación de la forma emitida por este
traductor. No analiza el flujo arbitrario de otros dialectos GLSL.

## Resultados medidos

- Se regeneraron las 30 fuentes y se recompilaron los 30 candidatos con UAM
  de este repositorio, identificador de fuente `cb4b40da7dfd5490`. La
  selección inicial usó el informe anterior de desbordes. Una segunda ejecución reprodujo los 30 desbordes y verificó los candidatos a partir de sus nuevos registros de UAM. Los 30 módulos y el nuevo
  informe coinciden byte a byte con los archivados, también después de
  reutilizar la caché. El traductor actualizado volvió a producir el mismo
  GLSL para estas 30 claves.
- Se verificaron los controles, cabeceras de cómputo DKSH y recursos de los
  30 módulos. Cada grupo usa 128 × 1 × 1 invocaciones, de 75 a 102 registros
  por hilo, de 12.032 a 20.224 bytes de memoria compartida por grupo, incluidos
  los 4.096 bytes de HMMA, y 2.048 bytes de memoria local por warp. Este último
  valor cabe en la cola pequeña de 8.192 bytes por warp. La reconstrucción
  en memoria de las 30 entradas de paquete recuperó todos los módulos sin
  enlaces omitidos ni descartados.
- En Mesa llvmpipe, LLVM 19.1.7, se ejecutó una prueba de trazado por función.
  Cada elemento de A, B y C recibió una etiqueta única. Una versión
  instrumentada de cada FMA comprobó los operandos y el orden de los 16
  términos. Pasaron 512 cadenas y 8.192 productos por función en cuatro warps.
- La prueba numérica por separado usó las FMA de ambas funciones. Se compararon
  324 matrices con una referencia CPU independiente. Cada función coincidió
  bit a bit en 41.472 resultados FP16 y 82.944 palabras compartidas. El corpus
  incluye las 256 combinaciones de índices de K, 64 casos pseudoaleatorios y
  cuatro casos de cancelación, redondeo al par, cero con signo y subnormales.
  Las entradas son finitas. La prueba también ejercita desbordes al empaquetar.
- Los nueve métodos públicos pasaron, incluidas mutaciones que alteran el orden
  de los productos, los operandos, las escrituras a C, la condición del warp,
  el desplazamiento de memoria o un módulo ya almacenado en caché.

## Reproducción

La prueba pública usa matrices sintéticas y puede omitir la ejecución GL si
no hay EGL y OpenGL 4.3. El verificador privado exige ambos y devuelve error
si no están disponibles. Las rutas de extracción y trabajo deben permanecer
fuera del árbol publicado.

```sh
python3 -I tests/shaders/test_hmma_compact.py -v
python3 -I tools/shaders/o2n_shbuild.py --no-profile --hmma-candidates \
  "$EXTRACT" "$WORK"
python3 -I tests/shaders/verify_hmma_gl.py "$EXTRACT" "$WORK"
```

También se puede limitar el segundo comando con `--keys` a las 30 claves de
cómputo NDSR. El último comando comprueba las memorias de compilación de
UAM, los hashes y los errores de TGSI. Con `--archive "$ARCHIVE"` comprueba
los módulos y `failed.txt` del archivo privado contra las fuentes, controles
y metadatos del directorio de trabajo. Esa variante permite contrastar
candidatos anteriores sin atribuir los errores históricos a una ejecución
nueva.

## Límite de la evidencia

Las dos funciones se ejecutaron aisladas en un programa de prueba con los
128 hilos activos. Solo en ese programa se agregó `barrier()` después de
cada `memoryBarrierShared()` para que el emulador de OpenGL pueda ejecutar
los 32 hilos de cada warp en tandas. Una barrera de todo el grupo dentro de
una rama tomada por algunos warps puede bloquear el juego. El código generado
para el juego conserva las barreras originales.

Quedan por contrastar la ejecución de los DKSH en GM20B, la visibilidad entre
invocaciones dentro del warp con la sincronización real, las lecturas entre
invocaciones adyacentes del programa completo y la salida de los despachos con
los recursos reales. Tampoco se certifican los casos con entrada infinita o
NaN ni el redondeo interno de la HMMA física de Ampere. La reproducción del
traductor en software no demuestra que la consola llegue al primer fotograma.
