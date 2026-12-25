import * as T from './three.module.js'

export function makeScene({ points, axis, width, height, frameCount }) {
  const canvas = document.querySelector('canvas')
  const renderer = new T.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true })
  renderer.setSize(width, height)
  renderer.setClearColor(0x0b1626)
  const scene = new T.Scene()
  const camera = new T.OrthographicCamera(-16 / 9, 16 / 9, 1, -1, 0.1, 20)
  camera.position.z = 6

  // A rigid rotation aligns the projection axis with display X. Use one isotropic scale.
  const u = new T.Vector3(...axis).normalize()
  const orient = new T.Quaternion().setFromUnitVectors(u, new T.Vector3(1, 0, 0))
  const cloud = points.map(p => new T.Vector3(...p).applyQuaternion(orient))
  const residual = cloud.reduce((m, v) => Math.max(m, Math.hypot(v.y, v.z)), 0)
  const scale = Math.min(1.45, 0.84 / (residual + 0.16))
  const group = new T.Group()
  scene.add(group)
  group.scale.setScalar(scale)
  const gold = 0xffbd70, green = 0x58d7c4, pale = 0xe5f6fd
  const segments = (vertices, color) => {
    const geometry = new T.BufferGeometry().setFromPoints(vertices)
    const object = new T.LineSegments(geometry, new T.LineBasicMaterial({ color, transparent: true, depthWrite: false }))
    group.add(object)
    return object.material
  }
  const extent = 1.08
  const vector = (x, y = 0, z = 0) => new T.Vector3(x, y, z)
  const ticks = []
  for (let i = -10; i <= 10; i++) {
    const size = i % 5 === 0 ? 0.047 : 0.019
    ticks.push(vector(i / 10, -size), vector(i / 10, size))
  }
  const markings = segments(ticks, gold)
  const stem = new T.Mesh(new T.CylinderGeometry(0.004, 0.004, 2 * extent, 12),
    new T.MeshBasicMaterial({ color: gold, transparent: true, depthWrite: false }))
  stem.rotation.z = Math.PI / 2
  group.add(stem)
  const tip = new T.Mesh(new T.ConeGeometry(0.022, 0.066, 12), stem.material)
  tip.rotation.z = -Math.PI / 2
  tip.position.x = extent
  group.add(tip)
  const traces = segments(cloud.flatMap(p => [p, vector(p.x)]), 0x8caac5)

  const markerRadius = Math.max(0.006, Math.min(0.031, 0.18 / Math.sqrt(cloud.length)))
  const sphere = new T.SphereGeometry(markerRadius, 14, 10)
  const markers = new T.InstancedMesh(sphere,
    new T.MeshStandardMaterial({ color: green, roughness: 0.4 }), cloud.length)
  const origins = new T.InstancedMesh(sphere,
    new T.MeshBasicMaterial({ color: pale, transparent: true, depthWrite: false }), cloud.length)
  markers.frustumCulled = origins.frustumCulled = false
  group.add(markers, origins)
  const matrix = new T.Matrix4()
  cloud.forEach((p, i) => origins.setMatrixAt(i, matrix.makeScale(0.66, 0.66, 0.66).setPosition(p)))
  const main = new T.DirectionalLight(pale, 2.6)
  main.position.set(-1, 3, 4)
  scene.add(main, new T.HemisphereLight(0xffffff, 0x66849a, 1.45))
  const smooth = (t, start, end) => {
    const f = T.MathUtils.clamp((t - start) / (end - start), 0, 1)
    return f * f * (3 - 2 * f)
  }
  return frame => {
    const t = frame / (frameCount - 1)
    const intro = 1 - smooth(t, 0, 0.6)
    const amount = smooth(t, 0.40, 0.85)
    const axisIn = smooth(t, 0.12, 0.34)
    const traceIn = smooth(t, 0.29, 0.45) * (1 - 0.83 * smooth(t, 0.86, 1))
    group.rotation.set(intro * 0.87, -intro * 0.55, 0.075 + 0.07 * intro, 'ZYX')
    stem.material.opacity = axisIn
    markings.opacity = 0.65 * axisIn
    traces.opacity = traceIn * Math.min(0.46, 100 / cloud.length)
    origins.material.opacity = traceIn * 0.5
    cloud.forEach((p, i) => {
      markers.setMatrixAt(i, matrix.makeTranslation(p.x, p.y * (1 - amount), p.z * (1 - amount)))
    })
    markers.instanceMatrix.needsUpdate = true
    renderer.render(scene, camera)
    if (renderer.getContext().isContextLost()) throw new Error('WebGL context lost')
    return canvas.toDataURL('image/png').split(',')[1]
  }
}
