# CitronOS Native Liquid Glass

This is the AppKit translation of the optical and interaction model explored by [Glass-HQ/liquid-glass](https://github.com/Glass-HQ/liquid-glass), adapted to the pinned PureDarwin AppKit implementation. The upstream project is MIT licensed; CitronOS does not embed its browser renderer in the Darwin desktop.

## Rendering boundary

Glass-HQ captures HTML paint order and uses WebGL2 to compose backdrop tiles, refraction, tint, shine and spring-driven interactions. Darwin uses AppKit and the native compositor instead.

| Glass-HQ concept | CitronOS Darwin implementation |
|---|---|
| GlassSurface / regular material | `CitronGlassView` with `CitronGlassMaterialRegular` |
| Clear material | `CitronGlassMaterialClear` |
| Tinted material | `CitronGlassMaterialTinted` plus a restrained accent tint |
| Backdrop capture and blur | The host `NSWindow` blur inset; the view never claims to blur its own pixels |
| Refraction / bevel | Fine outer rim, inner edge and layered sheen; true geometric refraction remains a compositor capability to implement |
| Shine / pointer response | Shared specular treatment; pointer-follow lighting is a later interaction pass |
| Spring press response | Native control state and animation, respecting Reduce Motion |
| Light / dark optics | Resolve from `effectiveAppearance`, with independent alpha and edge contrast |

## Material rules

- **Clear:** low-opacity neutral film; the backdrop remains the visual subject.
- **Regular:** stronger neutral frost for toolbars and grouped controls.
- **Tinted:** regular frost with a restrained Citron lime/aqua tint.
- Every surface has a fine bright rim and a quieter inner edge.
- Text and icons sit above the material and retain normal contrast.
- Radius is a component token, not an arbitrary per-view number.
- Reduce Transparency must switch to a substantially more opaque, non-blurred surface.
- Reduce Motion disables pointer-follow and lift/press choreography, not functional feedback.

## Native component contract

`CitronGlassView` is the shared AppKit base for panels and grouped surfaces. `CitronGlassButton` is a real `NSButton` subclass with the same material renderer, native activation, focus ring and keyboard/accessibility behavior. Controls compose the shared renderer rather than implementing unrelated blur and tint. Its host window owns backdrop blur; the view owns material, tint, radius, specular edge and interior treatment. A control remains a real AppKit control for focus, keyboard navigation, accessibility and activation.

Initial adoption includes the searchable Launchpad panel, Settings grouped cards/action rows, native Menu Bar popovers for Wi-Fi, Sound, Calendar and Lookout, and the native Control Center status item. Those menus retain their existing hit-testing, network/audio backends, calendar navigation and status-item behavior while sharing the same regular glass material. Control Center uses the in-process PDWiFi and CoreAudio backends for network power/selection and audio mute/output volume; its 1x/2x icon assets ship with the native MenuBar bundle and are included in the managed update manifest. `CitronGlassButton` remains available for native controls that can use a real NSButton. Each surface must be checked in light/dark appearance, with Reduce Transparency, at VM resolution and at different display scales.

## Fidelity and limitations

The pinned PureDarwin AppKit headers provide `NSVisualEffectView`, but its current implementation explicitly describes its material as a tint for pixels inside its own window. It is not a replacement for host-window blur. The native implementation does not yet claim Glass-HQ's WebGL refraction or spring engine. Those are separate capabilities and must be implemented and tested at the compositor/control layer before being advertised.
