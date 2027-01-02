// Lets a test script wait for real time (development only): Lua gets one more function, WaitReal(milliseconds).
// Without it the sped-up test mode gives the game's own player almost no time to think, and every win would be unfair.
// gcc -O2 -shared -fPIC -o pace.so pace.c -ldl ; LD_PRELOAD=pace.so hwengine ... Nothing else in the game changes.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <time.h>
typedef struct lua_State lua_State;
extern double lua_tonumber(lua_State *, int);
extern void lua_pushcclosure(lua_State *, int (*)(lua_State *), int);
extern void lua_setfield(lua_State *, int, const char *);
static int wait_real(lua_State *L) {
    double ms = lua_tonumber(L, 1);
    struct timespec t = {(time_t)(ms / 1000), (long)((ms - 1000 * (long)(ms / 1000)) * 1e6)};
    nanosleep(&t, 0);
    return 0;
}
int luaopen_math(lua_State *L) {
    int (*real)(lua_State *) = dlsym(RTLD_NEXT, "luaopen_math");
    lua_pushcclosure(L, wait_real, 0);
    lua_setfield(L, -10002, "WaitReal");  // -10002: the table of globals in Lua 5.1
    return real(L);
}
