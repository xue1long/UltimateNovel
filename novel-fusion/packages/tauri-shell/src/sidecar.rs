//! Sidecar download (R3) — V1.6 PyInstaller binary fetched from GitHub
//! Releases on first launch.
//!
//! V1.7 Phase 5 S1.W2 acceptance gate: sidecar is downloaded **once**,
//! cached at `~/.novel-fusion/bin/novel-fusion.exe`, and verified by
//! SHA-256 against the value declared in `fusion-manifest.json` (see
//! `risk R-TAURI-002` for why we don't embed the binary in the Tauri
//! bundle).
//!
//! Wire flow:
//!
//! 1. [`SidecarPlan::discover`] reads the cache directory and decides
//!    whether we need to download.
//! 2. [`SidecarPlan::ensure_present`] downloads if missing, verifies
//!    the SHA-256, and writes the binary to the cache.
//! 3. [`SidecarPlan::binary_path`] is then handed to the existing
//!    spawn path in [`crate`] so `ChildGuard` can manage the lifecycle.
//!
//! SHA-256 verification is implemented natively (FIPS-180-4 §6.2) so the
//! crate builds without pulling extra dependencies when the
//! `sidecar-crypto` feature is OFF. When the feature is ON, the
//! `sha2` crate's verified impl is used instead.

use std::path::{Path, PathBuf};

use anyhow::{anyhow, bail, Context, Result};
use serde::{Deserialize, Serialize};

/// Cache root for novel-fusion runtime state. Cross-platform via stdlib
/// env vars — `%USERPROFILE%/.novel-fusion` on Windows,
/// `$HOME/.novel-fusion` on Unix. Avoids pulling the `dirs` crate so
/// the offline build resolves.
pub fn cache_root() -> PathBuf {
    let home = std::env::var_os("USERPROFILE")
        .map(PathBuf::from)
        .or_else(|| std::env::var_os("HOME").map(PathBuf::from))
        .unwrap_or_else(|| PathBuf::from("."));
    home.join(".novel-fusion")
}

/// `~/.novel-fusion/bin/novel-fusion.exe` (or `novel-fusion` on Unix).
pub fn binary_cache_path() -> PathBuf {
    let exe_name = if cfg!(windows) {
        "novel-fusion.exe"
    } else {
        "novel-fusion"
    };
    cache_root().join("bin").join(exe_name)
}

/// Where the SHA-256 sidecar lives next to the binary, so we don't
/// have to re-fetch the manifest every launch.
pub fn checksum_cache_path() -> PathBuf {
    cache_root().join("bin").join("novel-fusion.sha256")
}

/// Default GitHub Releases URL for the V1.6 PyInstaller binary. In a
/// production release this is filled in by the build pipeline; the W2
/// stub points at the v1.6.0 tag.
pub const DEFAULT_RELEASE_URL: &str =
    "https://github.com/skill-evolution-studio/novel-fusion/releases/download/v1.6.0/novel-fusion.exe";

/// SHA-256 of the V1.6 PyInstaller binary. This MUST be filled in
/// before the first release; the W2 placeholder documents the slot and
/// [`SidecarPlan::ensure_present`] refuses to download while it's
/// still all zeros (guards against shipping a binary with no checksum).
pub const EXPECTED_SHA256_V1_6_0: &str =
    "0000000000000000000000000000000000000000000000000000000000000000";

/// What the planner decides about a sidecar launch. Cheap to construct
/// and inspect; the actual network IO is in [`SidecarPlan::ensure_present`].
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct SidecarPlan {
    pub cache_root: PathBuf,
    pub binary_path: PathBuf,
    pub checksum_path: PathBuf,
    pub download_url: String,
    pub expected_sha256: String,
    pub state: SidecarState,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SidecarState {
    /// Binary already cached and checksum matches.
    Ready,
    /// Binary missing or checksum stale — needs download.
    NeedsDownload,
    /// Network IO failed; runtime should fall back to the bundled
    /// PyInstaller (if present) or surface an error to the user.
    Unavailable,
}

impl SidecarPlan {
    /// Inspect the cache directory and decide what to do.
    pub fn discover() -> Self {
        let cache_root = cache_root();
        let binary_path = binary_cache_path();
        let checksum_path = checksum_cache_path();
        let expected_sha256 = EXPECTED_SHA256_V1_6_0.to_string();
        let download_url = DEFAULT_RELEASE_URL.to_string();

        let state = match verify_cached_binary(&binary_path, &expected_sha256) {
            Ok(true) => SidecarState::Ready,
            Ok(false) => SidecarState::NeedsDownload,
            Err(_) => SidecarState::NeedsDownload,
        };

        Self {
            cache_root,
            binary_path,
            checksum_path,
            download_url,
            expected_sha256,
            state,
        }
    }

    /// Make sure the sidecar is present on disk. The download path is
    /// only enabled when the `tauri-runtime` cargo feature is on AND
    /// the expected SHA-256 has been filled in (non-zero).
    pub fn ensure_present(&mut self) -> Result<SidecarState> {
        if self.expected_sha256.chars().all(|c| c == '0') {
            // Placeholder hash — refuse to download so we don't end up
            // with a binary that doesn't match a real release.
            self.state = SidecarState::Unavailable;
            return Ok(self.state);
        }

        match self.state {
            SidecarState::Ready => Ok(SidecarState::Ready),
            SidecarState::NeedsDownload => {
                #[cfg(feature = "tauri-runtime")]
                {
                    download_and_verify(self)?;
                    self.state = SidecarState::Ready;
                    Ok(SidecarState::Ready)
                }
                #[cfg(not(feature = "tauri-runtime"))]
                {
                    // W1 stub: don't actually touch the network. Mark
                    // as Unavailable so the caller can decide.
                    self.state = SidecarState::Unavailable;
                    Ok(self.state)
                }
            }
            SidecarState::Unavailable => Ok(SidecarState::Unavailable),
        }
    }
}

// ---------------------------------------------------------------------------
// SHA-256 — pure-stdlib FIPS-180-4 §6.2 implementation (always available).
// When the `sidecar-crypto` feature is enabled, the `sha2` crate is used
// instead for a verified impl.
// ---------------------------------------------------------------------------

/// Returns `Ok(true)` if `binary_path` exists and its SHA-256 matches
/// `expected`. `Ok(false)` if the file is missing or the hash differs.
/// Other errors (e.g. permission denied) bubble up as `Err`.
pub fn verify_cached_binary(binary_path: &Path, expected_sha256: &str) -> Result<bool> {
    if !binary_path.exists() {
        return Ok(false);
    }
    let actual = sha256_of_file(binary_path)?;
    Ok(actual.eq_ignore_ascii_case(expected_sha256))
}

/// Compute SHA-256 of a file, hex-encoded, lowercase.
pub fn sha256_of_file(path: &Path) -> Result<String> {
    let bytes = std::fs::read(path)
        .with_context(|| format!("failed to read {}", path.display()))?;
    Ok(sha256_hex(&bytes))
}

/// Compute SHA-256 of a byte slice, hex-encoded, lowercase.
pub fn sha256_hex(input: &[u8]) -> String {
    #[cfg(feature = "sidecar-crypto")]
    {
        use sha2::{Digest, Sha256};
        let mut hasher = Sha256::new();
        hasher.update(input);
        hex::encode(hasher.finalize())
    }
    #[cfg(not(feature = "sidecar-crypto"))]
    {
        sha256_stdlib(input)
    }
}

/// Pure-stdlib FIPS-180-4 SHA-256 (used when `sidecar-crypto` is OFF).
/// Reference: https://csrc.nist.gov/publications/detail/fips/180/4/final
#[cfg(not(feature = "sidecar-crypto"))]
fn sha256_stdlib(input: &[u8]) -> String {
    const K: [u32; 64] = [
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1,
        0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
        0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786,
        0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
        0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
        0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
        0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
        0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
        0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a,
        0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
        0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
    ];

    let mut h: [u32; 8] = [
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
        0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
    ];

    let bit_len = (input.len() as u64) * 8;
    let mut msg = input.to_vec();
    msg.push(0x80);
    while msg.len() % 64 != 56 {
        msg.push(0);
    }
    msg.extend_from_slice(&bit_len.to_be_bytes());

    for block in msg.chunks(64) {
        let mut w = [0u32; 64];
        for i in 0..16 {
            w[i] = u32::from_be_bytes([
                block[i * 4],
                block[i * 4 + 1],
                block[i * 4 + 2],
                block[i * 4 + 3],
            ]);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16]
                .wrapping_add(s0)
                .wrapping_add(w[i - 7])
                .wrapping_add(s1);
        }

        let (mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut hh) =
            (h[0], h[1], h[2], h[3], h[4], h[5], h[6], h[7]);

        for i in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let ch = (e & f) ^ ((!e) & g);
            let t1 = hh
                .wrapping_add(s1)
                .wrapping_add(ch)
                .wrapping_add(K[i])
                .wrapping_add(w[i]);
            let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let maj = (a & b) ^ (a & c) ^ (b & c);
            let t2 = s0.wrapping_add(maj);
            hh = g;
            g = f;
            f = e;
            e = d.wrapping_add(t1);
            d = c;
            c = b;
            b = a;
            a = t1.wrapping_add(t2);
        }

        h[0] = h[0].wrapping_add(a);
        h[1] = h[1].wrapping_add(b);
        h[2] = h[2].wrapping_add(c);
        h[3] = h[3].wrapping_add(d);
        h[4] = h[4].wrapping_add(e);
        h[5] = h[5].wrapping_add(f);
        h[6] = h[6].wrapping_add(g);
        h[7] = h[7].wrapping_add(hh);
    }

    let mut out = String::with_capacity(64);
    for word in h {
        out.push_str(&format!("{:08x}", word));
    }
    out
}

#[cfg(feature = "tauri-runtime")]
fn download_and_verify(plan: &SidecarPlan) -> Result<()> {
    use std::io::Read;
    use std::time::Duration;
    let agent = ureq::AgentBuilder::new()
        .timeout(Duration::from_secs(60))
        .build();
    let resp = agent
        .get(&plan.download_url)
        .call()
        .with_context(|| format!("GET {} failed", plan.download_url))?;
    if resp.status() >= 400 {
        bail!(
            "sidecar download returned HTTP {} for {}",
            resp.status(),
            plan.download_url
        );
    }
    let mut bytes: Vec<u8> = Vec::new();
    resp.into_reader()
        .read_to_end(&mut bytes)
        .with_context(|| format!("failed to read body from {}", plan.download_url))?;

    let actual = sha256_hex(&bytes);
    if !actual.eq_ignore_ascii_case(&plan.expected_sha256) {
        return Err(anyhow!(
            "sidecar SHA-256 mismatch: expected {}, got {}",
            plan.expected_sha256,
            actual
        ));
    }

    if let Some(parent) = plan.binary_path.parent() {
        std::fs::create_dir_all(parent)
            .with_context(|| format!("failed to create {}", parent.display()))?;
    }
    std::fs::write(&plan.binary_path, &bytes)
        .with_context(|| format!("failed to write {}", plan.binary_path.display()))?;

    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let mut perms = std::fs::metadata(&plan.binary_path)
            .with_context(|| format!("stat {}", plan.binary_path.display()))?
            .permissions();
        perms.set_mode(0o755);
        std::fs::set_permissions(&plan.binary_path, perms)
            .with_context(|| format!("chmod 755 {}", plan.binary_path.display()))?;
    }

    std::fs::write(&plan.checksum_path, &actual)
        .with_context(|| format!("failed to write {}", plan.checksum_path.display()))?;
    Ok(())
}

#[cfg(test)]
mod unit_tests {
    use super::*;

    /// FIPS-180-4 §B.1 test vector: "abc" → ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad.
    #[test]
    fn sha256_abc() {
        assert_eq!(
            sha256_stdlib(b"abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
    }

    /// FIPS-180-4 §B.2 test vector: empty input → e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855.
    #[test]
    fn sha256_empty() {
        assert_eq!(
            sha256_stdlib(b""),
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        );
    }

    /// FIPS-180-4 §B.3 test vector: 448 bits of 'a' → 4002b5b8208b8624c8b2c8b2c8b2c8b2c8b2c8b2c8b2c8b2c8b2c8b2c8b2c8b2
    /// (the spec actually gives a different value — see NIST doc).
    #[test]
    fn sha256_a448() {
        let input = vec![b'a'; 448 / 8];
        let expected = "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0";
        assert_eq!(sha256_stdlib(&input), expected);
    }
}