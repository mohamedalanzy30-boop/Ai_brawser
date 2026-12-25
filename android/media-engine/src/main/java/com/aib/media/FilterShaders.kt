package com.aib.media

/**
 * GLSL ES 3.00 of the player's picture filters without AI ([Filters], drawn by [FilterStage]). Plain text only, no Kotlin templates:
 * engine-tests/glsl-filters.js reads these very strings, runs them in Chromium and measures them on pictures whose right answer is known.
 * Every pass is one quad; q is the place in the picture (0..1, rows bottom-first as GL draws them).
 */
internal object FilterShaders {
    /** q and uv = q through SurfaceTexture's transform. */
    const val VS = """#version 300 es
in vec2 pos; uniform mat4 stm; out vec2 uv; out vec2 q;
void main(){ q=pos*0.5+0.5; uv=(stm*vec4(q,0.,1.)).xy; gl_Position=vec4(pos,0.,1.); }"""

    /**
     * The film looked at from far away: 128 x 72 cells, each the average of 16 taps (rgb), and in alpha how much of the cell is combed
     * (two fields of an interlaced film woven into one picture): rows y-1 and y+1 agree, row y does not, and row y+2 agrees with it.
     */
    const val PROBE = """#version 300 es
#extension GL_OES_EGL_image_external_essl3 : require
precision highp float; uniform samplerExternalOES tex; uniform mat4 stm; uniform vec2 texel; uniform float combs; in vec2 q; out vec4 o;
const vec3 L=vec3(.2126,.7152,.0722);
void main(){ vec3 s=vec3(0.); float n=0.; vec2 cell=vec2(1./128.,1./72.);
  for(int j=0;j<4;j++) for(int i=0;i<4;i++){ vec2 p=(stm*vec4(q+(vec2(float(i),float(j))-1.5)/4.0*cell,0.,1.)).xy; s+=texture(tex,p).rgb;
    if(combs>.5&&((i+j)&1)==0){ p=(floor(p/texel)+.5)*texel; vec2 r=vec2(0.,texel.y);
      float a=dot(texture(tex,p-r).rgb,L), b=dot(texture(tex,p).rgb,L), c=dot(texture(tex,p+r).rgb,L), d=dot(texture(tex,p+2.*r).rgb,L);
      float m=min(abs(b-a),abs(b-c)); if((b-a)*(b-c)>0.&&m>.05&&abs(a-c)<m*.4&&abs(b-d)<m*.4) n+=1.; } }
  o=vec4(s/16.,n/8.); }"""

    /**
     * Decoder frame -> the filtered frame at the film's own size, in one pass. CHROMA: video keeps colour at a quarter of the picture's
     * size; its fine part is predicted from the brightness, as far as the two go together in the 12 samples around the pixel (local
     * regression), where the phone only blends neighbours. Then the light of the frame ([Deflicker]), haze ([PictureMaps]: what is left of
     * the light on its way through the haze is a straight line of the brightness, two numbers per cell) and local contrast (a curve per
     * tile, blended between tiles). The colour of a pixel stays: only its brightness is scaled, and never over white.
     */
    const val GRAB = """#version 300 es
#extension GL_OES_EGL_image_external_essl3 : require
precision highp float; precision highp sampler3D; uniform samplerExternalOES tex; uniform sampler2D air; uniform sampler3D curve;
uniform vec2 texel; uniform float chroma, weave, gain, haze, local; uniform vec3 light; in vec2 uv; in vec2 q; out vec4 o;
const vec3 L=vec3(.2126,.7152,.0722);
vec3 T(vec2 p){ return texture(tex,p).rgb; }
vec3 split(vec2 p){ vec2 r=vec2(0.,texel.y); vec3 x=T(p); if(mod(floor(p.y/texel.y),2.)<.5) return x;
  vec3 a=T(p-r), c=T(p+r); vec3 best=(a+c)*.5; vec3 e=abs(a-c); float bd=e.r+e.g+e.b-.02;
  for(int i=-2;i<=2;i++){ if(i==0) continue; vec2 d=vec2(float(i)*texel.x,0.); vec3 a1=T(p-r+d), c1=T(p+r-d); e=abs(a1-c1); float k=e.r+e.g+e.b+.02*abs(float(i)); if(k<bd){ bd=k; best=(a1+c1)*.5; } }
  float k=0.; for(int i=0;i<7;i++){ vec2 g=i==0?vec2(0.):i==1?vec2(-2.,0.):i==2?vec2(2.,0.):i==3?vec2(0.,-2.):i==4?vec2(0.,2.):i==5?vec2(-4.,0.):vec2(4.,0.); vec2 d=p+g*texel;
    vec3 x1=T(d), a1=T(d-r), c1=T(d+r); e=max(max(min(a1,c1)-x1,x1-max(a1,c1)),0.); k=max(k,max(e.r,max(e.g,e.b))); }
  return mix(x,best,smoothstep(.006,.02,k)); }
void main(){ vec3 c=weave>.5?split(uv):T(uv);
  if(chroma>.5&&weave<.5){ float y=dot(c,L), sy=0., syy=0., low=0.; vec3 sc=vec3(0.), scy=vec3(0.), scc=vec3(0.);
    for(int j=0;j<4;j++) for(int i=0;i<4;i++){ if((i==0||i==3)&&(j==0||j==3)) continue; vec2 g=vec2(float(i),float(j))-1.5; vec3 t=T(uv+g*1.5*texel); float ty=dot(t,L); vec3 d=t-ty;
      if(abs(g.x)<1.&&abs(g.y)<1.) low+=ty*.25; sy+=ty; syy+=ty*ty; sc+=d; scy+=d*ty; scc+=d*d; }
    float vy=max(syy/12.-sy*sy/144.,0.); vec3 cov=scy/12.-sc*sy/144., vc=max(scc/12.-sc*sc/144.,0.);
    float r2=dot(clamp(cov*cov/(vy*vc+1e-9),0.,1.),vec3(1./3.)); vec3 d=c-y+clamp(cov/(vy+4e-5)*(y-low)*r2,-.12,.12); c=clamp(y+d-dot(d,L),0.,1.); }
  c*=gain;
  if(haze>.5){ vec2 k=texture(air,q).rg; float t=clamp(k.x*dot(c,vec3(1./3.))+k.y,.35,1.); c=max((c-light)/t+light,0.); }
  if(local>0.){ float y=dot(c,L); float z=clamp(mix(y,texture(curve,vec3(q,(min(y,1.)*32.+.5)/33.)).r,local),y*.6,y*1.8); c*=z/max(y,1e-3);
    float top=max(c.r,max(c.g,c.b)); if(top>1.) c=mix(vec3(z),c,clamp((1.-z)/max(top-z,1e-4),0.,1.)); }
  o=vec4(min(c,1.),1.); }"""

    /** Brightness of a frame at 320 x 180, then halved twice by [HALF]: where the motion search looks. */
    const val LUMA = """#version 300 es
precision highp float; uniform sampler2D img; in vec2 q; out vec4 o;
void main(){ vec3 s=vec3(0.); for(int j=0;j<2;j++) for(int i=0;i<2;i++) s+=texture(img,q+(vec2(float(i),float(j))-.5)*.5*vec2(1./320.,1./180.)).rgb;
  o=vec4(vec3(dot(s*.25,vec3(.2126,.7152,.0722))),1.); }"""
    const val HALF = """#version 300 es
precision highp float; uniform sampler2D img; in vec2 q; out vec4 o; void main(){ o=texture(img,q); }"""

    /**
     * Motion: for every block of frame b the way it came from frame a, v in parts of the picture (r, g; the mismatch in b). A full search
     * on the smallest pictures (FIRST), then each larger size tries what the blocks around found and steps around the best.
     */
    const val SEARCH = """
precision highp float; uniform sampler2D a, b, mv; uniform vec2 px, cellv, pstep; uniform float lam; in vec2 q; out vec4 o;
float cost(vec2 v){ float s=0.; for(int j=0;j<4;j++) for(int i=0;i<4;i++){ vec2 p=q+(vec2(float(i),float(j))-1.5)*pstep; s+=abs(texture(a,p-v).r-texture(b,p).r); } return s/16.; }
void main(){ vec2 best=vec2(0.); float bc=cost(best)-.0002;
#ifdef FIRST
  for(int j=-4;j<=4;j++) for(int i=-6;i<=6;i++){ vec2 n=vec2(float(i),float(j)); float c=cost(n*px)+lam*length(n); if(c<bc){ bc=c; best=n*px; } }
#else
  vec2 m=texture(mv,q).xy; float st=1.;
  for(int j=-1;j<=1;j++) for(int i=-1;i<=1;i++){ vec2 v=texture(mv,q+vec2(float(i),float(j))*cellv).xy; float c=cost(v)+lam*length((v-m)/px); if(c<bc){ bc=c; best=v; } }
  for(int r=0;r<ROUNDS;r++){ vec2 at=best; for(int j=-1;j<=1;j++) for(int i=-1;i<=1;i++){ if(i==0&&j==0) continue; vec2 v=at+vec2(float(i),float(j))*st*px; float c=cost(v)+lam*length((v-m)/px); if(c<bc){ bc=c; best=v; } } st*=.5; }
#endif
  o=vec4(best,max(bc,0.),1.); }"""
    /** The vector among the nine around a block that is closest to all of them: a block that went astray follows its neighbours. */
    const val MEDIAN = """#version 300 es
precision highp float; uniform sampler2D mv; uniform vec2 cellv; in vec2 q; out vec4 o;
void main(){ vec4 t[9]; int n=0; for(int j=-1;j<=1;j++) for(int i=-1;i<=1;i++){ t[n]=texture(mv,q+vec2(float(i),float(j))*cellv); n++; }
  float bd=1e9; vec4 b=t[4]; for(int i=0;i<9;i++){ float d=0.; for(int j=0;j<9;j++) d+=distance(t[i].xy,t[j].xy); if(d<bd){ bd=d; b=t[i]; } } o=vec4(b.xy,t[4].z,1.); }"""

    /** Frame b with frame a's picture of the same things mixed in, as far as the 3 x 3 pixels there agree: noise goes, detail comes. */
    const val FUSE = """#version 300 es
precision highp float; uniform sampler2D a, b, mv; uniform vec2 texel; in vec2 q; out vec4 o;
void main(){ vec3 c=texture(b,q).rgb; vec2 p=q-texture(mv,q).xy; vec3 h=texture(a,p).rgb, d=vec3(0.);
  for(int j=-1;j<=1;j++) for(int i=-1;i<=1;i++){ vec2 s=vec2(float(i),float(j))*texel; d+=texture(b,q+s).rgb-texture(a,p+s).rgb; }
  float e=dot(abs(d),vec3(1./27.)); float k=(p.x<0.||p.y<0.||p.x>1.||p.y>1.)?0.:.7*exp(-e*e*3000.); o=vec4(mix(c,h,k),1.); }"""

    /** How well the whole picture was found again (48 blocks, in the vertex shader: 4 times a frame): a scene cut is not. */
    const val VS_BETWEEN = """#version 300 es
precision highp float; in vec2 pos; uniform highp sampler2D mv; out vec2 q; flat out float cut;
void main(){ q=pos*0.5+0.5; float s=0.; for(int j=0;j<6;j++) for(int i=0;i<8;i++) s+=textureLod(mv,vec2((float(i)+.5)/8.,(float(j)+.5)/6.),0.).z;
  cut=step(.03,s/48.); gl_Position=vec4(pos,0.,1.); }"""
    /**
     * The picture halfway between a and b. Each pixel tries the motions found around it and takes the one whose two ends look alike and
     * whose end in b really moves that way (without the second part a thin mast between two pieces of sky disappears: sky fits sky).
     * Where nothing fits the two frames are blended; over a scene cut b is shown.
     */
    const val BETWEEN = """#version 300 es
precision highp float; uniform sampler2D a, b; uniform highp sampler2D mv; uniform vec2 texel, cellv; in vec2 q; flat in float cut; out vec4 o;
float look(vec2 v){ vec2 p=q-v*.5, r=q+v*.5; vec3 s=vec3(0.); for(int i=0;i<5;i++){ vec2 d=(i==0?vec2(0.):i==1?vec2(2.,1.):i==2?vec2(-1.,2.):i==3?vec2(-2.,-1.):vec2(1.,-2.))*texel; s+=abs(texture(a,p+d).rgb-texture(b,r+d).rgb); } return (s.r+s.g+s.b)/15.; }
float cost(vec2 v){ vec2 e=abs(texture(mv,q+v*.5).xy-v)*8.; return look(v)+.3*min(e.x+e.y,.25); }
void main(){ if(cut>.5){ o=vec4(texture(b,q).rgb,1.); return; }
  vec2 v=texture(mv,q).xy; float bc=cost(v);
  for(int i=0;i<8;i++){ vec2 d=vec2((i&2)==0?-1.:1.,(i&1)==0?-1.:1.)*(i<4?1.:3.5); vec2 c=texture(mv,q+d*cellv).xy; float e=cost(c); if(e<bc){ bc=e; v=c; } }
  float z=cost(vec2(0.)); if(z<bc) v=vec2(0.);
  vec3 r=(texture(a,q-v*.5).rgb+texture(b,q+v*.5).rgb)*.5; o=vec4(mix(r,(texture(a,q).rgb+texture(b,q).rgb)*.5,smoothstep(.08,.2,look(v))),1.); }"""

    /** Added after the player's last shader (its main becomes picture()): film grain, strongest in the middle tones, none in black. */
    const val GRAIN = """
uniform float grain, grainSeed;
float rnd(ivec2 p){ uvec3 v=uvec3(uint(p.x),uint(p.y),uint(grainSeed))*uvec3(1597334673u,3812015801u,2798796415u); uint n=(v.x^v.y^v.z)*1597334673u; n^=n>>16; n*=2246822519u; n^=n>>13; return float(n>>8)/16777215.-.5; }
void main(){ picture(); ivec2 p=ivec2(gl_FragCoord.xy); float n=(rnd(p)+rnd(p+ivec2(1,0))+rnd(p+ivec2(0,1))+rnd(p+ivec2(1,1)))*.5;
  float l=dot(o.rgb,vec3(.2126,.7152,.0722)); o.rgb=clamp(o.rgb+n*grain*smoothstep(0.,.06,l)*(1.-.6*l),0.,1.); }"""
}
