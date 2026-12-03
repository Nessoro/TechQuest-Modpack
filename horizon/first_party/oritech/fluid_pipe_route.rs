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

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(super) enum FaceMode {
    Idle,
    Closed,
    Connected,
    Extract,
}

impl FaceMode {
    pub(super) fn parse(state: &str) -> Option<Self> {
        match state {
            "idle" => Some(Self::Idle),
            "closed" => Some(Self::Closed),
            "connected" => Some(Self::Connected),
            "extract" => Some(Self::Extract),
            _ => None,
        }
    }

    pub(super) fn property(self) -> &'static str {
        match self {
            Self::Idle => "idle",
            Self::Closed => "closed",
            Self::Connected => "connected",
            Self::Extract => "extract",
        }
    }

    pub(super) fn extraction_toggle(self) -> Self {
        match self {
            Self::Extract => Self::Connected,
            _ => Self::Extract,
        }
    }

    pub(super) fn connection_toggle(self, peer: Option<Self>) -> Self {
        if self == Self::Closed || peer == Some(Self::Closed) {
            Self::Connected
        } else {
            Self::Closed
        }
    }

    pub(super) fn pipe_leg(self, peer: Self) -> Leg {
        if self == Self::Connected && peer == Self::Connected {
            Leg::Pipe
        } else {
            Leg::Closed
        }
    }

    pub(super) fn has_arm(self) -> bool {
        matches!(self, Self::Connected | Self::Extract)
    }

    /// An unloaded neighbor leaves its last observed shape in place.
    pub(super) fn with_neighbor(self, neighbor: Option<Neighbor>) -> Self {
        if self == Self::Closed {
            return self;
        }
        match neighbor {
            None => self,
            Some(Neighbor::Pipe) => Self::Connected,
            Some(Neighbor::Provider) if self == Self::Extract => Self::Extract,
            Some(Neighbor::Provider) => Self::Connected,
            Some(Neighbor::Absent) => Self::Idle,
        }
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(super) enum Neighbor {
    Absent,
    Pipe,
    Provider,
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

    #[test]
    fn wrench_modes_are_separate_from_extraction_and_persist_as_state_names() {
        for mode in [
            FaceMode::Idle,
            FaceMode::Closed,
            FaceMode::Connected,
            FaceMode::Extract,
        ] {
            assert_eq!(FaceMode::parse(mode.property()), Some(mode));
        }
        assert_eq!(FaceMode::parse("true"), None);
        assert_eq!(FaceMode::Connected.extraction_toggle(), FaceMode::Extract);
        assert_eq!(FaceMode::Extract.extraction_toggle(), FaceMode::Connected);
        assert_eq!(FaceMode::Extract.connection_toggle(None), FaceMode::Closed);
        assert_eq!(
            FaceMode::Closed.connection_toggle(None),
            FaceMode::Connected
        );
        assert_eq!(
            FaceMode::Connected.connection_toggle(Some(FaceMode::Closed)),
            FaceMode::Connected
        );
    }

    #[test]
    fn topology_distinguishes_idle_closed_and_unloaded_faces() {
        use FaceMode::{Closed, Connected, Extract, Idle};
        use Neighbor::{Absent, Pipe, Provider};
        assert_eq!(Idle.with_neighbor(Some(Pipe)), Connected);
        assert_eq!(Connected.with_neighbor(Some(Absent)), Idle);
        assert_eq!(Closed.with_neighbor(Some(Pipe)), Closed);
        assert_eq!(Closed.with_neighbor(Some(Provider)), Closed);
        assert_eq!(Extract.with_neighbor(Some(Provider)), Extract);
        assert_eq!(Extract.with_neighbor(Some(Pipe)), Connected);
        assert_eq!(Extract.with_neighbor(Some(Absent)), Idle);
        assert_eq!(Extract.with_neighbor(None), Extract);
        assert_eq!(Connected.with_neighbor(None), Connected);
        assert_eq!(Idle.pipe_leg(Connected), Leg::Closed);
        assert_eq!(Extract.pipe_leg(Connected), Leg::Closed);
        assert!(!Idle.has_arm() && !Closed.has_arm());
        assert!(Connected.has_arm() && Extract.has_arm());
    }

    #[test]
    fn closing_either_face_blocks_the_route_until_the_edge_is_reopened() {
        use FaceMode::{Closed, Connected};
        let west = [15, 64, 0];
        let east = [16, 64, 0];
        let inlet = [14, 64, 0];
        let outlet = [17, 64, 0];
        for (west_mode, east_mode, count) in [
            (Connected, Closed, 0),
            (Closed, Connected, 0),
            (Connected, Connected, 1),
        ] {
            let leg = |from: Pos, _, next: Pos| match (from, next) {
                (p, q) if p == west && q == east => west_mode.pipe_leg(east_mode),
                (p, q) if p == east && q == west => east_mode.pipe_leg(west_mode),
                (p, q) if (p == west && q == inlet) || (p == east && q == outlet) => Leg::Receiver,
                _ => Leg::Closed,
            };
            assert_eq!(route(west, inlet, leg).unwrap().len(), count);
            assert_eq!(route(east, outlet, leg).unwrap().len(), count);
        }
    }
}
