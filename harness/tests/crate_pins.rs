//! The crate facts the runners rely on, pinned beside the crate's version (bsv-script-lean #40's post-close
//! ask from #20/#24, carried to #31): a later bsv-rs that models a block from before Genesis changes
//! what `engine.rs`'s `word_for` must do, so the facts are asserted here at 0.12.0 (`src/script/flags.rs` at
//! `v0.12.0` = `8c9d0bf7`: `ProtocolEra::at_height` 115, `mainnet` 127, `ScriptFlags::block` 351, `standard` 381,
//! `is_mempool_word` 401, `max_script_num_length` 416, `check` 563) and run by `make check-pins`
//! (`tools/check_pins.py`, the site "bsv-rs crate facts"). A failure here is a pin drift, never a verdict.
use bsv_rs::script::{ProtocolEra, ScriptFlags};

#[test]
fn protocol_era_is_none_below_genesis_and_named_above() {
    // flags.rs:115 (at 0.12.0): `None` below the Genesis height; PostGenesis to the Chronicle height; PostChronicle from it
    assert_eq!(
        ProtocolEra::mainnet(620_537),
        None,
        "a block from before Genesis has no era in the crate"
    );
    assert_eq!(
        ProtocolEra::mainnet(620_538),
        Some(ProtocolEra::PostGenesis)
    );
    assert_eq!(
        ProtocolEra::mainnet(943_815),
        Some(ProtocolEra::PostGenesis)
    );
    assert_eq!(
        ProtocolEra::mainnet(943_816),
        Some(ProtocolEra::PostChronicle)
    );
    assert_eq!(ProtocolEra::mainnet(0), None);
    assert_eq!(ProtocolEra::at_height(5, 10, 20), None);
    assert_eq!(
        ProtocolEra::at_height(10, 10, 20),
        Some(ProtocolEra::PostGenesis)
    );
    assert_eq!(
        ProtocolEra::at_height(20, 10, 20),
        Some(ProtocolEra::PostChronicle)
    );
}

#[test]
fn block_and_standard_words_carry_both_utxo_markers_from_the_block_era() {
    // flags.rs:351 / 381 (at 0.12.0): the word's UTXO markers come from the BLOCK's era (`per_input(era)`), never
    // from the coin's height: a post-Chronicle block word sets both markers, a post-Genesis one the Genesis
    // marker alone. The reference derives them per input from the coin's height (`policy.h:225–243`), and so
    // does the runner (`engine.rs` `word_for`).
    let pc = ScriptFlags::block(ProtocolEra::PostChronicle);
    assert!(
        pc.contains(ScriptFlags::UTXO_AFTER_GENESIS)
            && pc.contains(ScriptFlags::UTXO_AFTER_CHRONICLE)
    );
    assert_eq!(
        pc.bits(),
        0x003D_462F,
        "the post-Chronicle block word of Params.derive at the default heights"
    );
    let pg = ScriptFlags::block(ProtocolEra::PostGenesis);
    assert!(
        pg.contains(ScriptFlags::UTXO_AFTER_GENESIS)
            && !pg.contains(ScriptFlags::UTXO_AFTER_CHRONICLE)
    );
    assert!(!pg.contains(ScriptFlags::CHRONICLE));
    let sc = ScriptFlags::standard(ProtocolEra::PostChronicle);
    assert!(
        sc.contains(ScriptFlags::UTXO_AFTER_GENESIS)
            && sc.contains(ScriptFlags::UTXO_AFTER_CHRONICLE)
    );
    assert_eq!(
        sc.bits(),
        0x003D_47FF,
        "the post-Chronicle relay word of Params.derive at the default heights"
    );
    let sg = ScriptFlags::standard(ProtocolEra::PostGenesis);
    assert!(
        sg.contains(ScriptFlags::UTXO_AFTER_GENESIS)
            && !sg.contains(ScriptFlags::UTXO_AFTER_CHRONICLE)
    );
}

#[test]
fn the_script_number_length_limit_is_the_reference_number_of_the_coin_era_and_the_path() {
    // flags.rs:401, 416 (at 0.12.0; bsv-rs#17, the spec's #20 Finding, eras-00041): under a block word the
    // limit is the coin's era's consensus width (`consensus.h:64`, `:66`), the Chronicle marker deciding it (the
    // runner's `word_for` sets it from the COIN's era); under a mempool word (the four standard-only bits present,
    // `is_mempool_word`) the node's `-maxscriptnumlengthpolicy`, 10,000 by default (`policy.h:156`), 0 = the
    // consensus limit. A word without `UTXO_AFTER_GENESIS` is a coin's from before Genesis (bsv-rs#1850): 4 bytes
    // (`consensus.h:62`) on either path.
    let block_g = ScriptFlags::block(ProtocolEra::PostGenesis);
    let block_c = ScriptFlags::block(ProtocolEra::PostChronicle);
    let std_c = ScriptFlags::standard(ProtocolEra::PostChronicle);
    assert!(!block_g.is_mempool_word() && !block_c.is_mempool_word() && std_c.is_mempool_word());
    assert_eq!(
        block_g.max_script_num_length(false, 10_000),
        750_000,
        "a post-Genesis coin on the block path"
    );
    assert_eq!(
        block_c.max_script_num_length(true, 10_000),
        32_000_000,
        "a post-Chronicle coin on the block path"
    );
    assert_eq!(block_c.without(ScriptFlags::UTXO_AFTER_CHRONICLE).max_script_num_length(false, 10_000), 750_000,
               "the block word of a post-Chronicle spend of a post-Genesis coin: the coin's width (eras-00041)");
    assert_eq!(
        std_c.max_script_num_length(true, 10_000),
        10_000,
        "the mempool path: the policy default"
    );
    assert_eq!(std_c.max_script_num_length(false, 10_000), 10_000);
    assert_eq!(
        std_c.max_script_num_length(true, 0),
        32_000_000,
        "0 selects the consensus limit"
    );
    let markers = ScriptFlags::UTXO_AFTER_GENESIS | ScriptFlags::UTXO_AFTER_CHRONICLE;
    for old in [block_c.without(markers), std_c.without(markers)] {
        assert!(old.check().is_ok(), "the crate judges under it");
        assert_eq!(
            old.max_script_num_length(false, 10_000),
            4,
            "a coin from before Genesis"
        );
    }
    assert_eq!(
        bsv_rs::script::flags::DEFAULT_SCRIPT_NUM_LENGTH_POLICY,
        10_000
    );
}
