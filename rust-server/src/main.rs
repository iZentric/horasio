//! OxiMC -- a Minecraft 1.16.5 server in Rust.
//!
//! What it is: a server that speaks protocol 754 well enough to accept a
//! connection, answer the status ping, log a player in, and send the chunks
//! around spawn so the client renders a world and can walk around in it.
//!
//! What it is not, and cannot be made into by adding code: a host for Java mods
//! and plugins. Those are .jar files whose code is loaded by a JVM's class
//! loader. There is no JVM here. FerrumC -- the most complete Rust attempt --
//! says the same thing in its own FAQ. What this server does instead is run
//! without one: no 8 s JVM boot, no 4 GB heap, a 2 MB binary.
//!
//! Every thread answers one client. The world is generated on the fly and is a
//! four-block floor, because the interesting question is the protocol and the
//! runtime, not terrain gen.

mod chunk;
mod proto;
mod session;

use std::io::Write;
use std::net::{TcpListener, TcpStream};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;
use std::time::Instant;

static ONLINE: AtomicUsize = AtomicUsize::new(0);

fn main() -> std::io::Result<()> {
    let addr = std::env::args()
        .nth(1)
        .unwrap_or_else(|| "0.0.0.0:25565".to_string());

    let start = Instant::now();
    let listener = TcpListener::bind(&addr)?;
    println!(
        "[oximc] listening on {} (bound in {} ms, no JVM)",
        addr,
        start.elapsed().as_millis()
    );
    println!("[oximc] protocol 754 / Minecraft 1.16.5, offline mode, no compression");

    let online = Arc::new(AtomicUsize::new(0));

    for stream in listener.incoming() {
        match stream {
            Ok(stream) => {
                let online = Arc::clone(&online);
                std::thread::spawn(move || {
                    handle(stream, online);
                });
            }
            Err(e) => eprintln!("[oximc] accept failed: {}", e),
        }
    }
    Ok(())
}

fn handle(stream: TcpStream, online: Arc<AtomicUsize>) {
    let peer = stream
        .peer_addr()
        .map(|a| a.to_string())
        .unwrap_or_else(|_| "?".into());
    // A client that never sends a byte should not hold a thread for ever.
    let _ = stream.set_read_timeout(Some(std::time::Duration::from_secs(30)));
    let _ = stream.set_nodelay(true);

    let before = online.fetch_add(1, Ordering::SeqCst);
    println!("[oximc] + {} (online {})", peer, before + 1);

    // Session takes ownership of the stream. A clone for logging is not worth
    // an error path: if the clone fails the client is already gone.
    let result = session::Session::new(stream).run();

    let after = online.fetch_sub(1, Ordering::SeqCst) - 1;
    match result {
        Ok(()) => println!("[oximc] - {} (online {})", peer, after),
        Err(e) => eprintln!("[oximc] ! {}: {} (online {})", peer, e, after),
    }
}
