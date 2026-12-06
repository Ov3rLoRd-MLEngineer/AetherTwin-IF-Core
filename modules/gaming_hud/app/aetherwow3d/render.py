"""
Rendu OpenGL hors écran (moderngl) : la scène est dessinée dans une image que l'appli pygame affiche ensuite.

Éclairage simple (ambiant + deux lumières directionnelles), découpe alpha, transparences après l'opaque,
anticrénelage 4x. Le squelette (étape 2) arrive dans une texture de matrices : pas de limite de nombre d'os.
"""
import math

import numpy as np

VS = """
#version 330
uniform mat4 mvp;
uniform mat4 model;
uniform sampler2D bones;
uniform int skinned;
in vec3 in_pos; in vec3 in_normal; in vec4 in_uv; in vec4 in_bone; in vec4 in_weight;
out vec3 v_normal; out vec4 v_uv;
mat4 bone(int i) {
    return mat4(texelFetch(bones, ivec2(0, i), 0), texelFetch(bones, ivec2(1, i), 0),
                texelFetch(bones, ivec2(2, i), 0), texelFetch(bones, ivec2(3, i), 0));
}
void main() {
    vec4 p = vec4(in_pos, 1.0);
    vec4 n = vec4(in_normal, 0.0);
    if (skinned == 1) {
        vec4 w = in_weight / 255.0;
        float total = w.x + w.y + w.z + w.w;
        if (total > 0.0) {
            mat4 m = bone(int(in_bone.x)) * w.x + bone(int(in_bone.y)) * w.y
                   + bone(int(in_bone.z)) * w.z + bone(int(in_bone.w)) * w.w;
            m = m / total;
            p = m * p;
            n = m * n;
        }
    }
    v_normal = normalize(mat3(model) * n.xyz);
    v_uv = in_uv;
    gl_Position = mvp * p;
}
"""

FS = """
#version 330
uniform sampler2D tex;
uniform int blend;
uniform int uv_set;
uniform int has_tex;
in vec3 v_normal; in vec4 v_uv;
out vec4 color;
void main() {
    vec2 uv = uv_set == 1 ? v_uv.zw : v_uv.xy;
    vec4 c = has_tex == 1 ? texture(tex, uv) : vec4(0.75, 0.75, 0.75, 1.0);
    if (blend == 1 && c.a < 0.5) discard;
    if (blend == 0) c.a = 1.0;
    vec3 n = normalize(v_normal);
    if (!gl_FrontFacing) n = -n;
    float light = 0.45 + 0.55 * max(dot(n, normalize(vec3(0.4, 0.7, 0.9))), 0.0)
                + 0.2 * max(dot(n, normalize(vec3(-0.6, 0.3, -0.5))), 0.0);
    color = vec4(c.rgb * min(light, 1.25), c.a);
}
"""

# repère du jeu (x avant, y gauche, z haut) → OpenGL (x droite, y haut, z vers l'écran)
GAME_TO_GL = np.array([[0, 1, 0, 0], [0, 0, 1, 0], [1, 0, 0, 0], [0, 0, 0, 1]], dtype=np.float32)


def perspective(fov_y, aspect, near, far):
    f = 1.0 / math.tan(fov_y / 2)
    return np.array([[f / aspect, 0, 0, 0], [0, f, 0, 0],
                     [0, 0, (far + near) / (near - far), 2 * far * near / (near - far)], [0, 0, -1, 0]], np.float32)


def rotation_y(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s, 0], [0, 1, 0, 0], [-s, 0, c, 0], [0, 0, 0, 1]], np.float32)


def rotation_x(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1]], np.float32)


def translation(x, y, z):
    m = np.eye(4, dtype=np.float32)
    m[:3, 3] = (x, y, z)
    return m


class Renderer:
    def __init__(self, ctx=None):
        import moderngl
        self.moderngl = moderngl
        self.ctx = ctx or moderngl.create_standalone_context()
        self.prog = self.ctx.program(vertex_shader=VS, fragment_shader=FS)
        self.size = (0, 0)
        self._fbo = self._resolve = None
        self._white = self.ctx.texture((1, 1), 4, b"\xff\xff\xff\xff")
        self._identity = None

    def _targets(self, size):
        if size == self.size:
            return
        self.size = size
        for obj in (self._fbo, self._resolve):
            if obj is not None:
                obj.release()
        samples = min(4, self.ctx.max_samples)
        self._fbo = self.ctx.framebuffer(self.ctx.renderbuffer(size, 4, samples=samples),
                                         self.ctx.depth_renderbuffer(size, samples=samples))
        self._resolve = self.ctx.simple_framebuffer(size, components=4)

    def upload(self, scene):
        """Envoie la scène à la carte graphique ; rend un objet à passer à `draw`."""
        ctx = self.ctx
        n = len(scene.positions)
        if n == 0:
            raise ValueError("modèle sans maillage : rien à afficher")
        data = np.zeros(n, dtype=[("p", "f4", 3), ("n", "f4", 3), ("uv", "f4", 4), ("b", "f4", 4), ("w", "f4", 4)])
        data["p"], data["n"], data["uv"] = scene.positions, scene.normals, scene.uvs
        data["b"], data["w"] = scene.bone_ids, scene.bone_weights
        vbo = ctx.buffer(data.tobytes())
        textures = {}
        for key, (w, h, rgba) in scene.textures.items():
            tex = ctx.texture((w, h), 4, rgba)
            tex.build_mipmaps()
            tex.filter = (self.moderngl.LINEAR_MIPMAP_LINEAR, self.moderngl.LINEAR)
            tex.repeat_x = tex.repeat_y = True
            textures[key] = tex
        parts = []
        for part in sorted(scene.parts, key=lambda p: (p.blend >= 2, p.order)):
            if not len(part.indices):
                continue
            ibo = ctx.buffer(part.indices.astype("u4").tobytes())
            vao = ctx.vertex_array(self.prog, [(vbo, "3f 3f 4f 4f 4f", "in_pos", "in_normal", "in_uv", "in_bone",
                                                "in_weight")], ibo)
            parts.append((vao, ibo, part))
        return {"vbo": vbo, "parts": parts, "textures": textures, "scene": scene}

    def release(self, gpu):
        for vao, ibo, _part in gpu["parts"]:
            vao.release()
            ibo.release()
        gpu["vbo"].release()
        for tex in gpu["textures"].values():
            tex.release()

    def bone_texture(self, matrices):
        """Matrices d'os (n, 4, 4) → texture (4 texels par os, colonnes de la matrice)."""
        n = max(1, len(matrices))
        cols = np.ascontiguousarray(np.transpose(np.asarray(matrices, np.float32), (0, 2, 1))) if len(matrices) else \
            np.eye(4, dtype=np.float32)[None]
        tex = self.ctx.texture((4, n), 4, cols.tobytes(), dtype="f4")
        tex.filter = (self.moderngl.NEAREST, self.moderngl.NEAREST)
        return tex

    def draw(self, gpu, size, yaw=0.0, pitch=0.15, zoom=1.0, bones=None, pan=(0.0, 0.0)):
        """Dessine et rend les octets RGBA (de haut en bas) de l'image `size`."""
        ctx, prog = self.ctx, self.prog
        self._targets(size)
        self._fbo.use()
        ctx.clear(0.0, 0.0, 0.0, 0.0)
        ctx.enable(self.moderngl.DEPTH_TEST)
        scene = gpu["scene"]
        x0, y0, z0, x1, y1, z1 = scene.bounds
        center = np.array([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2, 1], np.float32)
        radius = max(0.1, 0.5 * math.sqrt((x1 - x0) ** 2 + (y1 - y0) ** 2 + (z1 - z0) ** 2))
        model = rotation_x(pitch) @ rotation_y(yaw) @ GAME_TO_GL @ translation(*-center[:3])
        distance = radius / math.tan(math.radians(20)) / max(0.2, zoom)
        view = translation(pan[0] * radius, pan[1] * radius, -distance)
        proj = perspective(math.radians(40), size[0] / max(1, size[1]), distance * 0.05, distance + radius * 4)
        mvp = proj @ view @ model
        prog["mvp"].write(np.ascontiguousarray(mvp.T).tobytes())
        prog["model"].write(np.ascontiguousarray(model.T).tobytes())
        bone_tex = None
        if bones is not None and len(bones):
            bone_tex = self.bone_texture(bones)
            bone_tex.use(1)
            prog["bones"].value = 1
            prog["skinned"].value = 1
        else:
            prog["skinned"].value = 0
        prog["tex"].value = 0
        for vao, _ibo, part in gpu["parts"]:
            tex = gpu["textures"].get(part.texture)
            (tex or self._white).use(0)
            prog["has_tex"].value = 1 if tex else 0
            prog["blend"].value = min(part.blend, 2)
            prog["uv_set"].value = part.uv_set
            if part.blend >= 2:
                mgl = self.moderngl
                ctx.enable(mgl.BLEND)
                if part.blend == 5:                                  # modulation
                    ctx.blend_func = mgl.DST_COLOR, mgl.ZERO
                elif part.blend == 6:                                # modulation x2
                    ctx.blend_func = mgl.DST_COLOR, mgl.SRC_COLOR
                elif part.blend >= 3:                                # additifs (3, 4, 7)
                    ctx.blend_func = mgl.SRC_ALPHA, mgl.ONE
                else:
                    ctx.blend_func = mgl.SRC_ALPHA, mgl.ONE_MINUS_SRC_ALPHA
                ctx.depth_mask = False
            else:
                ctx.disable(self.moderngl.BLEND)
                ctx.depth_mask = True
            vao.render()
        ctx.depth_mask = True
        ctx.disable(self.moderngl.BLEND)
        ctx.copy_framebuffer(self._resolve, self._fbo)
        raw = self._resolve.read(components=4)
        if bone_tex is not None:
            bone_tex.release()
        image = np.frombuffer(raw, np.uint8).reshape(size[1], size[0], 4)[::-1]
        return np.ascontiguousarray(image).tobytes()
