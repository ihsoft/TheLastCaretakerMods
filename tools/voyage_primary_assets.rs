//! Companion to jmap_dumper, built inside its private source copy.
//! Only the mapping producer invokes this, in the same stock menu session.
use jmap_dumper::{
    ConfigOverrides, connect, read_prop,
    containers::{FName, FScriptArray},
    mem::{BlockCache, ProcessHandle, Ptr},
    objects::{FUObjectArray, ZArrayProperty, ZStructProperty},
};
use serde_json::{Value, json};

type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;

fn main() -> Result<()> {
    smol::block_on(capture())
}

async fn capture() -> Result<()> {
    let mut args = std::env::args().skip(1);
    let pid: i32 = args.next().ok_or("missing Voyage PID")?.parse()?;
    let address = args.next().ok_or("missing GUObjectArray")?;
    let build = args.next().ok_or("missing Steam build")?;
    let engine = args.next().ok_or("missing engine version")?;
    if engine != "5.8" {
        return Err("review the primary asset reader for this engine version".into());
    }
    let array = u64::from_str_radix(address.trim_start_matches("0x"), 16)?;
    let image = patternsleuth::process::external::read_image_from_pid(pid)?;
    let ctx = connect(
        BlockCache::wrap(ProcessHandle::new(pid)),
        &image,
        ConfigOverrides {
            engine_version: Some((5, 8)),
            guobject_array: Some(array),
            ..Default::default()
        },
        None,
    ).await?;
    let objects = Ptr::<FUObjectArray>::new(ctx.uobjectarray, ctx.clone())?;
    let count = objects.num_elements().await? as usize;
    if !(10000..5000000).contains(&count) {
        return Err("unexpected Voyage object count".into());
    }
    let mut defaults = json!({});
    let mut settings = Value::Null;
    for i in 0..count {
        let Some(o) = objects.read_item_ptr(i).await? else { continue };
        let name = o.name_private().read().await?;
        let Some(cls) = name.strip_prefix("Default__") else { continue };
        let manager = cls == "AssetManagerSettings";
        let path = o.path().await?;
        if manager {
            if path != "/Script/Engine.Default__AssetManagerSettings" { continue }
        } else if !path.starts_with("/Script/Voyage.Default__") {
            continue;
        }
        let class = o.class_private().read().await?;
        if class.uobject().name_private().read().await? != cls {
            continue;
        }
        if !manager {
            let mut ancestor = Some(class.ustruct());
            while let Some(base) = &ancestor {
                if base.uobject().name_private().read().await? == "VoyageBaseDataAsset" { break }
                ancestor = base.super_struct().read().await?;
            }
            if ancestor.is_none() { continue }
        }
        let mut entry = json!({});
        let mut fields = class.ustruct().properties(true);
        while let Some(field) = fields.next().await {
            let f = field?;
            let key = f.zfield().name_private().read().await?;
            let needed = if manager {
                matches!(key.as_str(), "PrimaryAssetTypesToScan" | "bShouldManagerDetermineTypeAndName"
                    | "bShouldGuessTypeAndNameInEditor" | "PrimaryAssetTypeRedirects"
                    | "PrimaryAssetIdRedirects" | "DirectoriesToExclude")
            } else {
                matches!(key.as_str(), "Type" | "PrimaryAssetNameOverride")
            };
            if !needed { continue }
            entry[&key] = serde_json::to_value(read_prop(&f, &o.cast(), 0).await?
                .ok_or_else(|| format!("missing {cls}.{key}"))?)?;
            if key == "PrimaryAssetTypesToScan" {
                // jmap skips soft references. UE 5.8 FSoftObjectPtr stores
                // the two FTopLevelAssetPath names after its weak reference.
                let array = o.byte_offset(f.offset_internal().read().await? as usize).cast::<FScriptArray>();
                let data = array.data().read().await?.ok_or("empty scan list")?;
                let inner = f.cast::<ZArrayProperty>().inner().read().await?;
                let stride = inner.element_size().read().await? as usize;
                let mut members = inner.cast::<ZStructProperty>().struct_().read().await?.ustruct().properties(false);
                while let Some(member) = members.next().await {
                    let m = member?;
                    if m.zfield().name_private().read().await? != "AssetBaseClass" { continue }
                    let offset = m.offset_internal().read().await? as usize;
                    if m.element_size().read().await? != 40 || offset + 40 > stride {
                        return Err("unexpected soft class layout".into());
                    }
                    for (j, row) in entry[&key].as_array_mut().ok_or("invalid scan list")?.iter_mut().enumerate() {
                        let path = data.byte_offset(j * stride + offset + 8);
                        let module = path.cast::<FName>().read().await?;
                        let name = path.byte_offset(8).cast::<FName>().read().await?;
                        row["AssetBaseClass"] = json!(format!("{module}.{name}"));
                    }
                }
            }
        }
        if manager {
            settings = entry;
        } else {
            defaults[cls] = entry;
        }
    }
    if settings.is_null() || defaults["VoyageBaseDataAsset"].is_null() {
        return Err("missing Voyage primary asset reflection".into());
    }
    println!("{}", json!({
        "steamBuildId": build, "engineVersion": engine,
        "settings": settings, "defaults": defaults,
    }));
    Ok(())
}
