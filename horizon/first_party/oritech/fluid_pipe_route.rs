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

/// Spend one extractor's budget over the network, even when a destination
/// refuses all of the fluid or accepts only part of the current offer.
pub(super) fn distribute(
    destinations: BTreeSet<Endpoint>,
    mut remaining: i32,
    mut transfer: impl FnMut(Endpoint, i32) -> i32,
) {
    for endpoint in destinations {
        if remaining <= 0 {
            break;
        }
        remaining -= transfer(endpoint, remaining).clamp(0, remaining);
    }
}

/// Horizon represents water levels as 333, 666 and 1000 mB. Find a shared
/// step before draining one cauldron into another, since a 1 mB remainder
/// cannot be put back into the source by the stock move.
pub(super) fn cauldron_offer(fluid: &str, from: i32, to: i32, budget: i32) -> i32 {
    if fluid == "minecraft:lava" {
        return if from == 1000 && to == 0 && budget >= 1000 {
            1000
        } else {
            0
        };
    }
    const LEVELS: [i32; 4] = [0, 333, 666, 1000];
    if fluid != "minecraft:water" || !LEVELS.contains(&from) || !LEVELS.contains(&to) {
        return 0;
    }
    LEVELS
        .into_iter()
        .filter_map(|left| {
            let moved = from - left;
            (moved > 0 && moved <= budget && LEVELS.contains(&(to + moved))).then_some(moved)
        })
        .max()
        .unwrap_or(0)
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

    #[test]
    fn one_budget_crosses_a_refusal_and_a_partial_fill() {
        let destinations = (0..4)
            .map(|x| Endpoint {
                pos: [x, 0, 0],
                face: 0,
            })
            .collect();
        let mut attempts = Vec::new();
        distribute(destinations, 500, |endpoint, limit| {
            let received = [0, 250, 600, 0][endpoint.pos[0] as usize].min(limit);
            attempts.push((endpoint.pos[0], limit, received));
            received
        });
        assert_eq!(attempts, [(0, 500, 0), (1, 500, 250), (2, 250, 250)]);
    }

    #[test]
    fn cauldron_moves_only_a_quantity_both_levels_can_hold() {
        assert_eq!(cauldron_offer("minecraft:water", 1000, 0, 500), 0);
        assert_eq!(cauldron_offer("minecraft:water", 1000, 0, 667), 0);
        assert_eq!(cauldron_offer("minecraft:water", 1000, 0, 1000), 1000);
        assert_eq!(cauldron_offer("minecraft:water", 1000, 666, 500), 334);
        assert_eq!(cauldron_offer("minecraft:water", 666, 333, 500), 333);
        assert_eq!(cauldron_offer("minecraft:water", 666, 666, 1000), 0);
        assert_eq!(cauldron_offer("minecraft:lava", 1000, 0, 500), 0);
        assert_eq!(cauldron_offer("minecraft:lava", 1000, 0, 1000), 1000);
        assert_eq!(cauldron_offer("minecraft:lava", 1000, 333, 1000), 0);
    }
}
