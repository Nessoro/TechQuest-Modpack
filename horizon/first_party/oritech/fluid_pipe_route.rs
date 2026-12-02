use std::collections::{BTreeSet, VecDeque};

use horizon_core::geometry::Direction;

const MAX_PIPES: usize = 2048;

pub(super) type Pos = [i32; 3];

#[derive(Clone, Copy, Debug, Eq, Ord, PartialEq, PartialOrd)]
pub(super) struct Endpoint {
    pub(super) pos: Pos,
    pub(super) face: usize,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum Leg {
    Pipe,
    Receiver,
    Closed,
}

pub(super) fn adjacent(pos: Pos, face: Direction) -> Option<Pos> {
    let [x, y, z] = face.normal();
    Some([
        pos[0].checked_add(x)?,
        pos[1].checked_add(y)?,
        pos[2].checked_add(z)?,
    ])
}

pub(super) fn route(
    origin: Pos,
    source: Pos,
    mut leg: impl FnMut(Pos, Direction, Pos) -> Leg,
) -> Option<BTreeSet<Endpoint>> {
    let mut visited = BTreeSet::from([origin]);
    let mut queue = VecDeque::from([origin]);
    let mut destinations = BTreeSet::new();
    while let Some(node) = queue.pop_front() {
        for face in Direction::ALL {
            let Some(pos) = adjacent(node, face) else {
                continue;
            };
            match leg(node, face, pos) {
                Leg::Pipe if visited.insert(pos) => {
                    if visited.len() > MAX_PIPES {
                        return None;
                    }
                    queue.push_back(pos);
                }
                Leg::Receiver if pos != source => {
                    destinations.insert(Endpoint {
                        pos,
                        face: face.opposite() as usize,
                    });
                }
                _ => {}
            }
        }
    }
    Some(destinations)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn traverses_five_pipes_and_excludes_source() {
        let targets = route([0, 64, 0], [-1, 64, 0], |_, _, [x, y, z]| match (x, y, z) {
            (0..=4, 64, 0) => Leg::Pipe,
            (-1 | 5, 64, 0) => Leg::Receiver,
            _ => Leg::Closed,
        })
        .unwrap();
        assert_eq!(
            targets,
            BTreeSet::from([Endpoint {
                pos: [5, 64, 0],
                face: Direction::West as usize
            }])
        );
    }

    #[test]
    fn broken_line_and_extract_only_exit_have_no_destination() {
        for connected in [false, true] {
            let targets = route([0, 64, 0], [-1, 64, 0], |_, _, [x, y, z]| match (x, y, z) {
                (0 | 1 | 3 | 4, 64, 0) => Leg::Pipe,
                (2, 64, 0) if connected => Leg::Pipe,
                (5, 64, 0) if !connected => Leg::Receiver,
                _ => Leg::Closed,
            })
            .unwrap();
            assert!(targets.is_empty());
        }
    }

    #[test]
    fn oversize_network_refuses_partial_discovery() {
        let targets = route([0, 64, 0], [-1, 64, 0], |_, _, [x, y, z]| match (x, y, z) {
            (0..=2048, 64, 0) => Leg::Pipe,
            (0, 65, 0) => Leg::Receiver,
            _ => Leg::Closed,
        });
        assert!(targets.is_none());
    }
}
