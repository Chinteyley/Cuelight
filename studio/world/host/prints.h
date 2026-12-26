// Everything that decides a shot's pixels, boiled down to 16 bytes, so that the next render knows a frame it
// has already. Part of `world.m`, which includes this once its lists are declared. See `draw/host/prints.h`.
//
// A shot's description is full of ids, and they differ from run to run: they are blanked, and the prints
// of what they stand for are added at the end. A new kind of id in `world_abi.h` belongs in here.
void studio_picture_print(uint32_t id, uint64_t print[2]);
void studio_picture_is(uint32_t id, const uint64_t print[2]);
uint32_t studio_dry(void);

// The engine's own text: one changed line of it traces every shot anew. `world_tests.blood` counts the files.
static const char engine[] = {
#embed "around.h"
#embed "around.m" prefix(, )
#embed "change.metal" prefix(, )
#embed "denoise.metal" prefix(, )
#embed "film.metal" prefix(, )
#embed "lens.metal" prefix(, )
#embed "look.metal" prefix(, )
#embed "more.metal" prefix(, )
#embed "oidn.h" prefix(, )
#embed "oidn.m" prefix(, )
#embed "prints.h" prefix(, )
#embed "trace.metal" prefix(, )
#embed "world.m" prefix(, )
#embed "world_abi.h" prefix(, )
#embed "../package.blood" prefix(, )
};

static Print mesh_print(id<MTLBuffer> v, id<MTLBuffer> t) {
    Hash h = hash_new();
    hash_add(&h, (size_t[2]){v.length, t.length}, 2 * sizeof(size_t));
    hash_add(&h, v.contents, v.length);
    hash_add(&h, t.contents, t.length);
    return hash_end(h);
}

static void add_picture(Hash *h, uint32_t id) {
    Print p = {0, 1}; // no picture
    if (id) studio_picture_print(id, (uint64_t *)&p);
    hash_print(h, p);
}

// `drawn` is the whole description in the order `studio_world_render` puts it together; `cleaner` is what
// takes the grain out.
static Print shot_print(NSData *drawn, size_t ni, size_t nb, size_t ns, size_t nm, size_t nd, size_t all, size_t ne, NSIndexSet *shading, bool moving, Print cleaner) {
    static Print ours;
    if (!print_sure(ours)) ours = print_of(engine, sizeof engine);
    Hash h = hash_new();
    hash_print(&h, ours);
    hash_print(&h, cleaner);
    // `moving` is found by comparing ids, so two shapes that are the same can still decide how it is drawn.
    hash_add(&h, (size_t[8]){ni, nb, ns, nm, nd, all, ne, moving}, 8 * sizeof(size_t));
    // Compiled together, one shader's macros reach the next.
    for (Film3 *film in film_order(shading)) hash_print(&h, film->source ? shader_print(film->source, film->path) : (Print){0, 0});

    NSMutableData *plain = [drawn mutableCopy];
    struct Item *items = plain.mutableBytes;
    uint32_t *shapes = (uint32_t *)((struct Body *)(items + ni) + nb);
    struct Lamp *lamps = (struct Lamp *)((float *)(shapes + ns) + nm + nd);
    struct Frame *f = (struct Frame *)((struct Eye *)(lamps + all) + ne);
    #define TAKE(x) ({ uint32_t was_ = (x); (x) = 0; was_; })
    for (size_t i = 0; i < ni; i++) {
        struct Item it = items[i];
        items[i].refs.x = items[i].refs.y = 0; // its first shape again; stamps
        items[i].matter.maps = (u4){0};
        items[i].matter.more.x = items[i].matter.more.y = items[i].matter.more.w = 0; // picture; stamps
        items[i].matter.live.x = 0;
        add_picture(&h, it.matter.maps.x);
        add_picture(&h, it.matter.maps.z);
        add_picture(&h, it.matter.maps.w);
        add_picture(&h, it.matter.more.x);
        uint32_t recipe = it.matter.maps.y, own = it.matter.live.x;
        hash_print(&h, !recipe ? (Print){0, 1} : recipe < recipes.count ? recipes[recipe]->print : (Print){0, 0});
        NSString *source = own && own <= films.count ? films[own - 1]->source : nil;
        hash_print(&h, !own ? (Print){0, 1} : source ? shader_print(source, films[own - 1]->path) : (Print){0, 0});
    }
    for (size_t i = 0; i < ns; i++) {
        Mesh3 *m = meshes[@(TAKE(shapes[i]))];
        hash_print(&h, m ? m->print : (Print){0, 0});
    }
    for (size_t i = 0; i < all; i++) {
        lamps[i].more.w = 0; // a stamp
        add_picture(&h, TAKE(lamps[i].more.x));
    }
    if (f->place.x > AROUND_PAINTED) { // the painted ones never change their number
        uint32_t which = TAKE(f->place.x);
        hash_print(&h, which <= arounds.count ? arounds[which - 1]->print : (Print){0, 0});
    }
    hash_add(&h, plain.bytes, plain.length);
    return hash_end(h);
}
