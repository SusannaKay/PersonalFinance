/* Eseguibile principale dell'app: prepara l'ambiente e passa al Python incluso.
 * Il Python resta dentro Contents/MacOS, così macOS usa nome e icona dell'app. */
#include <libgen.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#ifdef __APPLE__
#include <mach-o/dyld.h>
#endif

int main(int argc, char **argv) {
    char found[PATH_MAX], self[PATH_MAX], dir[PATH_MAX];
    char home[PATH_MAX + 64], engine[PATH_MAX + 64], script[PATH_MAX + 64];
#ifdef __APPLE__
    uint32_t size = sizeof found;
    if (_NSGetExecutablePath(found, &size) != 0) return 1;
#else
    ssize_t length = readlink("/proc/self/exe", found, sizeof found - 1);
    if (length < 0) return 1;
    found[length] = '\0';
#endif
    if (!realpath(found, self)) return 1;
    strcpy(dir, dirname(self));
    snprintf(home, sizeof home, "%s/../Resources/python", dir);
    snprintf(engine, sizeof engine, "%s/PersonalFinanceEngine", dir);
    snprintf(script, sizeof script, "%s/../Resources/app/mac_app/desktop.py", dir);

    unsetenv("PYTHONPATH");
    unsetenv("PYTHONSTARTUP");
    setenv("PYTHONHOME", home, 1);
    setenv("PYTHONNOUSERSITE", "1", 1);
    setenv("PYTHONDONTWRITEBYTECODE", "1", 1);

    char **args = calloc((size_t)argc + 2, sizeof *args);
    if (!args) return 1;
    args[0] = engine;
    args[1] = script;
    for (int i = 1; i < argc; i++) args[i + 1] = argv[i];
    execv(engine, args);
    perror("Personal Finance");
    return 1;
}
