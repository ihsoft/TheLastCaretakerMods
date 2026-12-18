"""Validate shipped mesh representations from the final IoStore package."""

MESH_CLASS = "/Script/Engine.StaticMesh"


def _vertex_count(positions, vertices):
    count = vertices.NumVertices if vertices is not None else 0
    if (count <= 0 or positions is None or positions.NumVertices != count
            or positions.Verts is None or len(positions.Verts) != count
            or vertices.UV is None or len(vertices.UV) != count):
        raise ValueError("Missing or incomplete ray-tracing vertex buffers")
    return count


def _owned_vertex_count(lod, versions):
    if not lod.bOwnsBuffers:
        raise ValueError("Independent ray-tracing proxy has no owned buffers")
    if lod.bBuffersInlined:
        return _vertex_count(lod.PositionVertexBuffer, lod.VertexBuffer)
    # CUE4Parse keeps streamed proxy LODs as bulk data. UE 5.8 SerializeBuffers
    # writes position and static mesh vertex buffers first, before colors/indices.
    data = lod.StreamableData.Data if lod.StreamableData is not None else None
    if not data:
        raise ValueError("Missing streamed ray-tracing vertex data")
    from CUE4Parse.UE4.Assets.Exports.StaticMesh import FStaticMeshVertexBuffer
    from CUE4Parse.UE4.Objects.Meshes import FPositionVertexBuffer
    from CUE4Parse.UE4.Readers import FByteArchive

    archive = FByteArchive("RayTracingProxy", data, versions)
    try:
        positions = FPositionVertexBuffer(archive)
        return _vertex_count(positions, FStaticMeshVertexBuffer(archive))
    finally:
        archive.Dispose()


def _ray_tracing(render, minimum, versions):
    proxy = render.RayTracingProxy
    if not render.bHasRayTracingProxy or proxy is None or not proxy.LODs:
        raise ValueError("Missing decoded ray-tracing proxy")
    if proxy.bUsingRenderingLODs:
        lods = render.LODs
        first = next((i for i, lod in enumerate(lods)
                      if lod.VertexBuffer is not None and lod.VertexBuffer.NumVertices > 0), None)
        if first is None:
            raise ValueError("No usable rendering LOD")
        index = min(max(first, minimum), len(lods) - 1)
        if index >= len(proxy.LODs) or proxy.LODs[index] is None or proxy.LODs[index].bOwnsBuffers:
            raise ValueError(f"Missing shared ray-tracing proxy LOD {index}")
        lod = lods[index]
        count = _vertex_count(lod.PositionVertexBuffer, lod.VertexBuffer)
    else:
        index = 0
        count = _owned_vertex_count(proxy.LODs[0], versions)
    return dict(usingRenderingLods=proxy.bUsingRenderingLODs, selectedLod=index, vertices=count)


def nanite_leaves(resources):
    """Decode all pages before exposing the highest-detail triangles."""
    if resources is None or not resources.NumRootPages or not resources.NumClusters:
        raise ValueError("Missing Nanite resources")
    resources.LoadAllPages()
    pages = resources.LoadedPages
    if not pages or len(pages) != len(resources.PageStreamingStates) or any(p is None for p in pages):
        raise ValueError("Incomplete Nanite pages")
    clusters = [cluster for page in pages for cluster in page.Clusters]
    if len(clusters) != resources.NumClusters:
        raise ValueError("Incomplete Nanite clusters")
    for cluster in clusters:
        if cluster.EdgeLength < 0:
            if (len(cluster.TriIndices) != cluster.NumTris or len(cluster.Vertices) != cluster.NumVerts
                    or any(vertex is None for vertex in cluster.Vertices)):
                raise ValueError("Incomplete Nanite triangle or vertex decode")
            yield cluster


def _inspect(mesh, minimum):
    render = mesh.RenderData
    resources = render.NaniteResources
    result = dict(nanite=bool(resources and resources.NumRootPages))
    if minimum is not None:
        triangles = sum(len(c.TriIndices) for c in nanite_leaves(resources))
        if triangles < minimum:
            raise ValueError(f"Decoded {triangles} Nanite triangles, expected at least {minimum}")
        result["decodedTriangles"] = triangles
    if result["nanite"]:
        # Tagged properties omit defaults. UStaticMesh enables RT by default.
        props = {str(t.Name): t.Tag.GenericValue for t in mesh.Properties
                 if str(t.Name) in ("bSupportRayTracing", "MinLOD", "MinQualityLevelLOD")}
        support = props.get("bSupportRayTracing", True)
        if type(support) is not bool:
            raise ValueError("Cannot determine ray-tracing support")
        result["supportRayTracing"] = support
        if support:
            if "MinQualityLevelLOD" in props:
                raise ValueError("Cannot determine the active quality-level minimum LOD")
            lod = props["MinLOD"].StructType.__implementation__.Value if "MinLOD" in props else 0
            result["rayTracing"] = _ray_tracing(render, lod, mesh.Owner.Provider.Versions)
    return result


def _lod_info(lod):
    positions, vertices = lod.PositionVertexBuffer, lod.VertexBuffer
    return dict(sections=len(lod.Sections), triangles=sum(s.NumTriangles for s in lod.Sections),
                vertices=positions.NumVertices if positions is not None else None,
                uvChannels=vertices.NumTexCoords if vertices is not None else None,
                hasVertexColors=bool(lod.ColorVertexBuffer and lod.ColorVertexBuffer.NumVertices),
                skipLod=lod.SkipLod)


def mesh_info(mesh, *, decode_nanite=False):
    """Include the same selected proxy and buffer checks used for shipping."""
    result = _inspect(mesh, 1 if decode_nanite else None)
    render = mesh.RenderData
    result["renderingLods"] = [_lod_info(lod) for lod in render.LODs]
    result["materials"] = []
    for slot in mesh.StaticMaterials or ():
        ref = slot.MaterialInterface.ResolvedObject if slot.MaterialInterface is not None else None
        result["materials"].append(dict(slot=str(slot.MaterialSlotName),
                                        material=str(ref.GetPathName()) if ref is not None else None))
    if render.Bounds is not None:
        origin, extent = render.Bounds.Origin, render.Bounds.BoxExtent
        result["bounds"] = dict(origin=[origin.X, origin.Y, origin.Z], extent=[extent.X, extent.Y, extent.Z])
    return result


def validate_meshes(game, container, packages, rows, requirements):
    meshes = {p for p in packages if rows.get(p, {}).get("class") == MESH_CLASS}
    missing = requirements.keys() - meshes
    if missing:
        raise ValueError(f"Required StaticMesh is not shipped: {sorted(missing)}")
    if not meshes:
        return {}
    results = {}
    with game.open_assets(container) as reader:
        for package in sorted(meshes):
            minimum = requirements.get(package)
            try:
                with reader.static_mesh(package, decode_nanite=minimum is not None) as mesh:
                    results[package] = _inspect(mesh, minimum)
            except Exception as error:
                raise ValueError(f"Invalid packed StaticMesh {package} in {container}: {error}") from error
    return dict(staticMeshes=results)
