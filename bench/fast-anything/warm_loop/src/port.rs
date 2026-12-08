//! Port of `warm_loop` from the demo app fast-anything profiles.
//!
//! The C original:
//!
//! ```c
//! double warm_loop(double acc, long n){
//!     for (long i=0;i<n;i++) acc += (double)(i%7) * 1.5;
//!     return acc;
//! }
//! ```
//!
//! It is ported literally, including the re-association: `acc` is accumulated
//! one term at a time in the same order the C loop does it, because
//! floating-point addition is not associative and summing the seven residues
//! and multiplying would give a different last bit for some inputs. fast-anything
//! replays the recorded calls against this and compares, so the last bit is the
//! thing being checked.
#![allow(non_snake_case)]

pub fn warm_loop(acc: f64, n: i64) -> Result<f64, String> {
    let mut acc = acc;
    let mut i: i64 = 0;
    while i < n {
        acc += (i % 7) as f64 * 1.5;
        i += 1;
    }
    Ok(acc)
}

#[cfg(test)]
mod tests {
    use super::warm_loop;

    #[test]
    fn matches_the_c_loop_for_the_recorded_inputs() {
        // 400 calls of 4000 iterations is what the demo app does; a smaller
        // version of the same shape is enough to catch an off-by-one in the
        // loop bound or a different residue order.
        let mut acc = 0.0f64;
        for _ in 0..4 {
            acc = warm_loop(acc, 4000).unwrap();
        }
        let mut expect = 0.0f64;
        for _ in 0..4 {
            for i in 0..4000i64 {
                expect += (i % 7) as f64 * 1.5;
            }
        }
        assert_eq!(acc.to_bits(), expect.to_bits(), "bit-exact, not approximately");
    }

    #[test]
    fn zero_iterations_returns_the_accumulator_untouched() {
        assert_eq!(warm_loop(12.5, 0).unwrap().to_bits(), 12.5f64.to_bits());
    }

    #[test]
    fn a_negative_count_does_nothing_like_the_c_loop() {
        // `for (long i=0; i<n; i++)` with n negative never enters the body.
        assert_eq!(warm_loop(1.0, -5).unwrap().to_bits(), 1.0f64.to_bits());
    }
}
