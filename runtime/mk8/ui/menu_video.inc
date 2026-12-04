#include "menu_language.h"

// Advanced pages keep their detailed help and dynamic readouts around the shared settings.
extern "C" bool mk8_settings_values_main_menu(void);

static bool mk8_video_toggle(Mk8MenuField field, const char *help) {
    const Mk8MenuOption &option = *mk8_menu_option(field);
    if (!mk8_menu_option_enabled(field, mk8_settings_values_main_menu())) opt_disable_next();
    bool value = __atomic_load_n(option.toggle, __ATOMIC_RELAXED);
    if (!opt_toggle(option.label, &value, option.default_index != 0, help)) return false;
    __atomic_store_n(option.toggle, value, __ATOMIC_RELAXED);
    return true;
}

static void mk8_video_choice(Mk8MenuField field, const char *help, bool wrap = true) {
    const Mk8MenuOption &option = *mk8_menu_option(field);
    int selected = mk8_menu_choice_index(field);
    if (selected < 0) selected = option.default_index;
    if (!mk8_menu_option_enabled(field, mk8_settings_values_main_menu())) opt_disable_next();
    const char *label=option.label;
    const char *const *names=option.names;
    if (field==MK8_MENU_THEME) {
        Mk8MenuLanguage lang=mk8_menu_language();
        label=mk8_menu_label(lang,mk8_theme_title);
        names=mk8_theme_labels(lang);
        help=mk8_menu_label(lang,mk8_theme_help);
    }
    if (opt_choice(label, &selected, names, option.count, option.default_index, help, wrap))
        *option.choice = option.values ? option.values[selected] : selected;
}

/* The F1 ImGui hub uses tab_display(), not the native settings-values rows.
   Read and write the same live configuration without changing the theme. */
static void mk8_mb_video_controls(void) {
    int sh=50, de=0, fl=0, ka=100, ga=150, di=1, re=1;
    FILE *f=fopen("vector-mb-live.txt","r");
    if(f){
        float a,b,g;int d,y,dir=1,rp=1;
        int n=fscanf(f,"%f %d %d %f %f %d %d",&a,&d,&y,&b,&g,&dir,&rp);
        fclose(f);
        if(n>=5 && a>=0 && a<=200 && b>=0 && b<=100 && g>=50 && g<=300 &&
           d>=0 && d<=3 && y>=0 && y<=1 && dir>=0 && dir<=2 && rp>=0 && rp<=3){
            sh=(int)a;de=d;fl=y;ka=(int)b;ga=(int)g;di=dir;re=rp;
        }
    }
    opt_heading("Vector Motion Blur");
    bool changed=false;
    changed |= opt_int("Shutter speed",&sh,0,200,5,50,"%d%%","0% disables motion blur.",NULL);
    changed |= opt_int("Kart protection",&ka,0,100,5,100,"%d%%","Experimental foreground protection.",NULL);
    changed |= opt_int("Velocity gain",&ga,50,300,10,150,"%d%%","Scale camera motion vectors.",NULL);
    static const char *const directions[]={"Centered","Outward","Inward"};
    static const char *const projections[]={"Original","Flip Y","Depth 0-1","Depth 0-1 + flip Y"};
    static const char *const debug[]={"Off","Velocity","HUD mask","Kart mask"};
    static const char *const flips[]={"Off","On"};
    changed |= opt_choice("Shutter direction",&di,directions,3,1,"Compare blur sampling directions.",false);
    changed |= opt_choice("Reprojection",&re,projections,4,1,"Split-screen camera convention.",false);
    changed |= opt_choice("Debug view",&de,debug,4,0,"Inspect velocity and protection masks.",false);
    changed |= opt_choice("Flip vertical velocity",&fl,flips,2,0,"Reverse vertical motion.",false);
    if(changed){
        f=fopen("vector-mb-live.txt","w");
        if(f){fprintf(f,"%d %d %d %d %d %d %d\n",sh,de,fl,ka,ga,di,re);fclose(f);}
    }
}
