//! Narrow bridge for the optional `parry3d-f64` mesh index, not a general
//! implementation of rstar 0.13. The upstream 0.14 scalar trait changed.
//! Parry uses finite f64 coordinates and only the two items below.

pub use spatial::{Point, RTree};

#[cfg(test)]
mod tests {
    use super::*;

    #[derive(Clone, Copy, Debug, PartialEq)]
    struct Vertex {
        position: [f64; 3],
        index: usize,
    }

    impl Point for Vertex {
        type Scalar = f64;
        const DIMENSIONS: usize = 3;

        fn generate(generator: impl FnMut(usize) -> f64) -> Self {
            Self {
                position: std::array::from_fn(generator),
                index: usize::MAX,
            }
        }

        fn nth(&self, index: usize) -> f64 {
            self.position[index]
        }
        fn nth_mut(&mut self, index: usize) -> &mut f64 {
            &mut self.position[index]
        }
    }

    fn distance(a: Vertex, b: Vertex) -> f64 {
        a.position
            .into_iter()
            .zip(b.position)
            .map(|(x, y)| (x - y).powi(2))
            .sum()
    }

    #[test]
    fn incremental_mesh_queries_match_a_linear_scan_after_tree_splits() {
        let mut tree = RTree::<Vertex>::new();
        let mut points = Vec::new();
        for i in 0..192 {
            let p = Vertex {
                position: [(i % 11) as f64, ((i / 11) % 8) as f64, (i / 88) as f64],
                index: i,
            };
            let nearest = tree.nearest_neighbor(p);
            let expected = points
                .iter()
                .copied()
                .map(|q| distance(q, p))
                .min_by(f64::total_cmp);
            assert_eq!(nearest.map(|q| distance(*q, p)), expected);
            tree.insert(p);
            points.push(p);
            assert_eq!(tree.size(), i + 1);
            let mut near = p;
            near.position[2] += 0.125;
            near.index = usize::MAX;
            assert_eq!(tree.nearest_neighbor(near), Some(&p));
        }
    }
}
