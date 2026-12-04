//! Partial views of the observed ASM tolerant topology layouts.
//!
//! [`decode`] is the qualified ASM 22700 profile. [`boundary`] reads the
//! record layout observed on ASM 22400 to 23200 and qualifies no inline curve.
//! The original entities remain raw. In particular, the saved scalar fields are
//! not a license to enlarge a geometric tolerance or discard inline geometry.
use crate::{AcisValue, CoedgeEntity, EdgeEntity, EntityRef, RawEntity, VertexEntity};

#[derive(Debug, Clone, PartialEq)]
pub struct TolerantVertex {
    pub vertex: VertexEntity,
    pub source_flag: i64,
    /// Three saved doubles, in source order. A value of -1 is unspecified.
    /// The meanings of the fields are not vendor-qualified.
    pub saved_scalars: [f64; 3],
}

#[derive(Debug, Clone, PartialEq)]
pub struct TolerantEdge {
    pub edge: EdgeEntity,
    pub saved_scalar: f64,
    pub embedded_version: i64,
}

#[derive(Debug, Clone, PartialEq)]
pub struct TolerantCoedge {
    pub coedge: CoedgeEntity,
    pub parameter_interval: [f64; 2],
    /// Uninterpreted attachment. [`decode`] admits only the null attachment;
    /// [`boundary`] also keeps a reference to a separate curve record.
    pub attachment: EntityRef,
    pub inline_curve: Option<Box<crate::supported_curve::SupportedCurve>>,
    /// Why an inline curve is present without a qualified view. Only
    /// [`boundary`] sets it; the curve stays in the raw record.
    pub inline_unqualified: Option<String>,
    /// The trailing integer of the record: 0 to 3 observed, not interpreted.
    /// It is 0 for the layout without that field.
    pub extension: i64,
}

#[derive(Debug, Clone, PartialEq)]
pub enum TolerantTopology {
    Vertex(TolerantVertex),
    Edge(TolerantEdge),
    Coedge(TolerantCoedge),
}

struct Reader<'a> {
    values: &'a [AcisValue],
    pos: usize,
}
impl Reader<'_> {
    fn take(&mut self) -> Result<&AcisValue, String> {
        let value = self
            .values
            .get(self.pos)
            .ok_or("truncated tolerant topology")?;
        self.pos += 1;
        Ok(value)
    }
    fn reference(&mut self) -> Result<EntityRef, String> {
        match self.take()? {
            AcisValue::Reference(r) => Ok(*r),
            _ => Err("expected topology reference".into()),
        }
    }
    fn int(&mut self) -> Result<i64, String> {
        match self.take()? {
            AcisValue::Integer(v) => v
                .to_string()
                .parse()
                .map_err(|_| "invalid topology integer".into()),
            _ => Err("expected topology integer".into()),
        }
    }
    fn zero(&mut self) -> Result<(), String> {
        if self.int()? == 0 {
            Ok(())
        } else {
            Err("unqualified topology extension".into())
        }
    }
    fn number(&mut self) -> Result<f64, String> {
        match self.take()? {
            AcisValue::Float(v) if v.is_finite() => Ok(*v),
            _ => Err("expected finite topology double".into()),
        }
    }
    fn boolean(&mut self) -> Result<bool, String> {
        match self.take()? {
            AcisValue::Bytes(v) if v == &[10] => Ok(true),
            AcisValue::Bytes(v) if v == &[11] => Ok(false),
            _ => Err("expected topology Boolean".into()),
        }
    }
    fn text(&mut self) -> Result<String, String> {
        match self.take()? {
            AcisValue::String(v) => Ok(v.clone()),
            _ => Err("expected topology string".into()),
        }
    }
}

/// Decode an additive partial view, without changing the model's entity kinds.
/// `None` means a different entity/version; `Err` means an unqualified layout.
pub fn decode(raw: &RawEntity, save_version: u32) -> Result<Option<TolerantTopology>, String> {
    if save_version != 22700 {
        return Ok(None);
    }
    let mut r = Reader {
        values: &raw.values,
        pos: 0,
    };
    let view = match raw.type_name.as_str() {
        "tvertex-vertex" => {
            let pattern = r.reference()?;
            let edge = r.reference()?;
            let source_flag = r.int()?;
            if !matches!(source_flag, 0 | 1) {
                return Err("unqualified vertex flag".into());
            }
            let point = r.reference()?;
            let saved_scalars = [r.number()?, r.number()?, r.number()?];
            if !(saved_scalars[0] == -1.0 || saved_scalars[0] >= 0.0)
                || saved_scalars[1..].iter().any(|v| *v < 0.0)
            {
                return Err("invalid saved vertex scalar".into());
            }
            r.zero()?;
            TolerantTopology::Vertex(TolerantVertex {
                vertex: VertexEntity {
                    raw: raw.clone(),
                    pattern,
                    edge,
                    point,
                },
                source_flag,
                saved_scalars,
            })
        }
        "tedge-edge" => {
            let edge = EdgeEntity {
                raw: raw.clone(),
                pattern: r.reference()?,
                start_vertex: r.reference()?,
                start_parameter: Some(r.number()?),
                end_vertex: r.reference()?,
                end_parameter: Some(r.number()?),
                coedge: r.reference()?,
                curve: r.reference()?,
                reversed: r.boolean()?,
                convexity: Some(r.text()?),
            };
            let saved_scalar = r.number()?;
            let embedded_version = r.int()?;
            if saved_scalar < 0.0 || embedded_version != 22601 {
                return Err("unqualified tolerant edge profile".into());
            }
            r.zero()?;
            TolerantTopology::Edge(TolerantEdge {
                edge,
                saved_scalar,
                embedded_version,
            })
        }
        "tcoedge-coedge" => {
            let pattern = r.reference()?;
            let next_coedge = r.reference()?;
            let previous_coedge = r.reference()?;
            let partner_coedge = r.reference()?;
            let edge = r.reference()?;
            let reversed = r.boolean()?;
            let loop_ref = r.reference()?;
            r.zero()?;
            let pcurve = r.reference()?;
            let parameter_interval = [r.number()?, r.number()?];
            if parameter_interval[0] > parameter_interval[1] {
                return Err("reversed tolerant coedge interval".into());
            }
            let attachment = r.reference()?;
            if attachment.0 != -1 {
                return Err("unqualified tolerant coedge attachment".into());
            }
            let inline_curve = match r.int()? {
                0 => {
                    if r.text()? != "null_curve" {
                        return Err("unqualified null coedge curve".into());
                    }
                    None
                }
                1 => {
                    if r.text()? != "intcurve" {
                        return Err("unqualified inline coedge curve".into());
                    }
                    let view = crate::supported_curve::decode(raw, r.pos, None)?;
                    if view.curve.knots.first() != Some(&parameter_interval[0])
                        || view.curve.knots.last() != Some(&parameter_interval[1])
                    {
                        return Err("inline curve and coedge intervals differ".into());
                    }
                    r.pos = view.value_end;
                    Some(Box::new(view))
                }
                _ => return Err("unqualified topology extension".into()),
            };
            r.zero()?;
            TolerantTopology::Coedge(TolerantCoedge {
                coedge: CoedgeEntity {
                    raw: raw.clone(),
                    pattern,
                    next_coedge,
                    previous_coedge,
                    partner_coedge,
                    edge,
                    reversed,
                    loop_ref,
                    pcurve,
                },
                parameter_interval,
                attachment,
                inline_curve,
                inline_unqualified: None,
                extension: 0,
            })
        }
        _ => return Ok(None),
    };
    if r.pos != r.values.len() {
        return Err("unconsumed tolerant topology fields".into());
    }
    Ok(Some(view))
}

/// Whether the three records end with an extension field.
#[derive(Clone, Copy, PartialEq, Eq)]
enum Layout {
    /// ASM 22400: no trailing field; a coedge may end with `null_curve`.
    Plain,
    /// ASM 22500 to 23200: one trailing integer.
    Extended,
}

fn layout(save_version: u32) -> Option<Layout> {
    match save_version {
        22400 => Some(Layout::Plain),
        22500 | 22600 | 22700 | 22800 | 22900 | 23000 | 23100 | 23200 => Some(Layout::Extended),
        _ => None,
    }
}

/// Step over an inline curve that has no qualified view: its sense, one
/// balanced subtype scope and the two bounds of its interval.
fn skip_inline_curve(values: &[AcisValue], start: usize) -> Result<usize, String> {
    let tag = |i: usize, t: u8| matches!(values.get(i), Some(AcisValue::Bytes(b)) if b == &[t]);
    if !(tag(start, 10) || tag(start, 11)) || !tag(start + 1, 15) {
        return Err("unqualified inline coedge curve".into());
    }
    let mut depth = 0usize;
    let mut pos = start + 1;
    loop {
        if pos >= values.len() {
            return Err("unclosed inline coedge curve".into());
        }
        if tag(pos, 15) {
            depth += 1;
        } else if tag(pos, 16) {
            depth -= 1;
            if depth == 0 {
                break;
            }
        }
        pos += 1;
    }
    pos += 1;
    for _ in 0..2 {
        if tag(pos, 11) {
            pos += 1;
        } else if tag(pos, 10)
            && matches!(values.get(pos + 1), Some(AcisValue::Float(v)) if v.is_finite())
        {
            pos += 2;
        } else {
            return Err("unqualified inline coedge curve interval".into());
        }
    }
    Ok(pos)
}

/// Read the record layout observed on ASM save versions 22400 to 23200.
///
/// This is wider than [`decode`]: the vertex flag may be 0 to 2 and each of
/// its scalars may be -1, the edge carries any embedded version up to the
/// save version, and a coedge may reference a separate curve record, carry
/// an inline curve without a qualified view, and end with an extension of 0
/// to 3. Nothing is interpreted beyond the layout: the caller has to check
/// every saved scalar against measured geometry before relying on it.
/// `None` means a different entity/version; `Err` means another layout.
pub fn boundary(raw: &RawEntity, save_version: u32) -> Result<Option<TolerantTopology>, String> {
    let Some(layout) = layout(save_version) else {
        return Ok(None);
    };
    let mut r = Reader {
        values: &raw.values,
        pos: 0,
    };
    let view = match raw.type_name.as_str() {
        "tvertex-vertex" => {
            let pattern = r.reference()?;
            let edge = r.reference()?;
            let source_flag = r.int()?;
            if !matches!(source_flag, 0..=2) {
                return Err("unqualified vertex flag".into());
            }
            let point = r.reference()?;
            let saved_scalars = [r.number()?, r.number()?, r.number()?];
            if saved_scalars.iter().any(|v| !(*v == -1.0 || *v >= 0.0)) {
                return Err("invalid saved vertex scalar".into());
            }
            if layout == Layout::Extended {
                r.zero()?;
            }
            TolerantTopology::Vertex(TolerantVertex {
                vertex: VertexEntity {
                    raw: raw.clone(),
                    pattern,
                    edge,
                    point,
                },
                source_flag,
                saved_scalars,
            })
        }
        "tedge-edge" => {
            let edge = EdgeEntity {
                raw: raw.clone(),
                pattern: r.reference()?,
                start_vertex: r.reference()?,
                start_parameter: Some(r.number()?),
                end_vertex: r.reference()?,
                end_parameter: Some(r.number()?),
                coedge: r.reference()?,
                curve: r.reference()?,
                reversed: r.boolean()?,
                convexity: Some(r.text()?),
            };
            let saved_scalar = r.number()?;
            let embedded_version = r.int()?;
            // The embedded version (22100 to 23100 observed) never exceeds
            // the save version of its container.
            if saved_scalar < 0.0 || !(20000..=i64::from(save_version)).contains(&embedded_version)
            {
                return Err("unqualified tolerant edge profile".into());
            }
            if layout == Layout::Extended {
                r.zero()?;
            }
            TolerantTopology::Edge(TolerantEdge {
                edge,
                saved_scalar,
                embedded_version,
            })
        }
        "tcoedge-coedge" => {
            let pattern = r.reference()?;
            let next_coedge = r.reference()?;
            let previous_coedge = r.reference()?;
            let partner_coedge = r.reference()?;
            let edge = r.reference()?;
            let reversed = r.boolean()?;
            let loop_ref = r.reference()?;
            r.zero()?;
            let pcurve = r.reference()?;
            let parameter_interval = [r.number()?, r.number()?];
            if parameter_interval[0] > parameter_interval[1] {
                return Err("reversed tolerant coedge interval".into());
            }
            let attachment = r.reference()?;
            let (inline_curve, inline_unqualified) = match r.int()? {
                0 => {
                    if r.text()? != "null_curve" {
                        return Err("unqualified null coedge curve".into());
                    }
                    (None, None)
                }
                1 => {
                    if r.text()? != "intcurve" {
                        return Err("unqualified inline coedge curve".into());
                    }
                    match crate::supported_curve::decode(raw, r.pos, None) {
                        Ok(view)
                            if view.curve.knots.first() == Some(&parameter_interval[0])
                                && view.curve.knots.last() == Some(&parameter_interval[1]) =>
                        {
                            r.pos = view.value_end;
                            (Some(Box::new(view)), None)
                        }
                        Ok(_) => {
                            r.pos = skip_inline_curve(&raw.values, r.pos)?;
                            (
                                None,
                                Some("inline curve and coedge intervals differ".to_string()),
                            )
                        }
                        Err(reason) => {
                            r.pos = skip_inline_curve(&raw.values, r.pos)?;
                            (None, Some(reason))
                        }
                    }
                }
                _ => return Err("unqualified topology extension".into()),
            };
            let extension = match layout {
                Layout::Extended => match r.int()? {
                    value @ 0..=3 => value,
                    _ => return Err("unqualified topology extension".into()),
                },
                Layout::Plain => {
                    if r.pos < r.values.len() && r.text()? != "null_curve" {
                        return Err("unqualified topology extension".into());
                    }
                    0
                }
            };
            TolerantTopology::Coedge(TolerantCoedge {
                coedge: CoedgeEntity {
                    raw: raw.clone(),
                    pattern,
                    next_coedge,
                    previous_coedge,
                    partner_coedge,
                    edge,
                    reversed,
                    loop_ref,
                    pcurve,
                },
                parameter_interval,
                attachment,
                inline_curve,
                inline_unqualified,
                extension,
            })
        }
        _ => return Ok(None),
    };
    if r.pos != r.values.len() {
        return Err("unconsumed tolerant topology fields".into());
    }
    Ok(Some(view))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn vertex_profile_is_bounded_and_lossless() {
        let mut raw = RawEntity::new(0, "tvertex-vertex");
        raw.values = vec![
            AcisValue::Reference(EntityRef(-1)),
            AcisValue::Reference(EntityRef(2)),
            AcisValue::Integer(1.into()),
            AcisValue::Reference(EntityRef(3)),
            AcisValue::Float(-1.0),
            AcisValue::Float(0.001),
            AcisValue::Float(0.002),
            AcisValue::Integer(0.into()),
        ];
        let Some(TolerantTopology::Vertex(v)) = decode(&raw, 22700).unwrap() else {
            panic!()
        };
        assert_eq!(v.vertex.raw, raw);
        assert_eq!(v.saved_scalars, [-1.0, 0.001, 0.002]);
        assert!(decode(&raw, 22600).unwrap().is_none());
        for len in 0..raw.values.len() {
            let mut truncated = raw.clone();
            truncated.values.truncate(len);
            assert!(decode(&truncated, 22700).is_err());
        }
        for bad in [-2.0, f64::NAN, f64::INFINITY] {
            let mut invalid = raw.clone();
            invalid.values[5] = AcisValue::Float(bad);
            assert!(decode(&invalid, 22700).is_err());
        }
        raw.values.push(AcisValue::Integer(0.into()));
        assert!(decode(&raw, 22700).is_err());
    }

    fn tag(value: u8) -> AcisValue {
        AcisValue::Bytes(vec![value])
    }

    fn coedge(tail: Vec<AcisValue>) -> RawEntity {
        let null = || AcisValue::Reference(EntityRef(-1));
        let mut raw = RawEntity::new(0, "tcoedge-coedge");
        raw.values = vec![
            null(),
            null(),
            null(),
            null(),
            null(),
            tag(11),
            null(),
            AcisValue::Integer(0.into()),
            null(),
            AcisValue::Float(0.0),
            AcisValue::Float(1.0),
            AcisValue::Reference(EntityRef(7)),
        ];
        raw.values.extend(tail);
        raw
    }

    #[test]
    fn boundary_layout_follows_the_save_version() {
        let mut vertex = RawEntity::new(0, "tvertex-vertex");
        vertex.values = vec![
            AcisValue::Reference(EntityRef(-1)),
            AcisValue::Reference(EntityRef(2)),
            AcisValue::Integer(2.into()),
            AcisValue::Reference(EntityRef(3)),
            AcisValue::Float(-1.0),
            AcisValue::Float(-1.0),
            AcisValue::Float(0.002),
            AcisValue::Integer(0.into()),
        ];
        // The qualified view does not know flag 2; the layout does.
        assert!(decode(&vertex, 22700).is_err());
        for version in [22500, 22700, 23200] {
            let Some(TolerantTopology::Vertex(v)) = boundary(&vertex, version).unwrap() else {
                panic!()
            };
            assert_eq!(v.source_flag, 2);
            assert_eq!(v.saved_scalars, [-1.0, -1.0, 0.002]);
            assert_eq!(v.vertex.raw, vertex);
        }
        assert!(boundary(&vertex, 22300).unwrap().is_none());
        assert!(boundary(&vertex, 23300).unwrap().is_none());
        // ASM 22400 has no trailing field.
        assert!(boundary(&vertex, 22400).is_err());
        let mut plain = vertex.clone();
        plain.values.pop();
        assert!(boundary(&plain, 22400).unwrap().is_some());
        assert!(boundary(&plain, 22500).is_err());
        for bad in [-2.0, f64::NAN, f64::INFINITY] {
            let mut invalid = vertex.clone();
            invalid.values[6] = AcisValue::Float(bad);
            assert!(boundary(&invalid, 23200).is_err());
        }
    }

    #[test]
    fn boundary_steps_over_an_inline_curve_without_a_view() {
        let inline = vec![
            AcisValue::Integer(1.into()),
            AcisValue::String("intcurve".into()),
            tag(11),
            tag(15),
            AcisValue::String("some_int_cur".into()),
            tag(15),
            AcisValue::Float(1.0),
            tag(16),
            tag(16),
            tag(10),
            AcisValue::Float(0.0),
            tag(11),
        ];
        let mut tail = inline.clone();
        tail.push(AcisValue::Integer(3.into()));
        let raw = coedge(tail);
        let Some(TolerantTopology::Coedge(c)) = boundary(&raw, 23100).unwrap() else {
            panic!()
        };
        assert_eq!(c.attachment, EntityRef(7));
        assert!(c.inline_curve.is_none());
        assert!(c.inline_unqualified.is_some());
        assert_eq!(c.extension, 3);
        assert_eq!(c.coedge.raw, raw);
        // The qualified view admits neither the attachment nor this curve.
        assert!(decode(&raw, 22700).is_err());
        // An unclosed scope, a missing extension and an unknown extension.
        let mut unclosed = inline.clone();
        unclosed.remove(8);
        unclosed.push(AcisValue::Integer(3.into()));
        assert!(boundary(&coedge(unclosed), 23100).is_err());
        assert!(boundary(&coedge(inline.clone()), 23100).is_err());
        let mut unknown = inline;
        unknown.push(AcisValue::Integer(4.into()));
        assert!(boundary(&coedge(unknown), 23100).is_err());
    }
}
