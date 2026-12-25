// ResxToResources.cs - Convierte un archivo .resx (XML) en .resources (binario).
//
// Hace lo mismo que la herramienta "resgen.exe" del SDK de Windows, que no
// viene con Windows. Así ResurgeBoot se puede compilar solo con lo que trae
// Windows 10/11 (.NET Framework 4.8). Lo usa build.ps1.
//
// Uso: ResxToResources.exe entrada.resx salida.resources

using System;
using System.Collections;
using System.Resources;

static class ResxToResources
{
    static int Main(string[] args)
    {
        if (args.Length != 2)
        {
            Console.Error.WriteLine("Uso: ResxToResources entrada.resx salida.resources");
            return 2;
        }
        int count = 0;
        using (var reader = new ResXResourceReader(args[0]))
        using (var writer = new ResourceWriter(args[1]))
        {
            foreach (DictionaryEntry entry in reader)
            {
                writer.AddResource((string)entry.Key, entry.Value);
                count++;
            }
        }
        Console.WriteLine(args[0] + " -> " + args[1] + " (" + count + " textos)");
        return 0;
    }
}
