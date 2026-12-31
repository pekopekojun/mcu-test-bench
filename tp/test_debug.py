from hil import Lab, tp


@tp.case(
    id="TP15",
    category1="SWD",
    category2="CPU識別",
    category3="正常系",
    description="CPUIDの上位8ビットから実装者コードを読み出す。",
    preparation="DUTのSWD端子とUSBデバッグプローブを接続する。",
    viewpoint="正常系",
    criteria="実装者コードがArmを示す0x41と一致すること。",
)
def test_tp15_read_arm_cpuid(lab: Lab, record):
    cpuid = lab.debug.read_memory(0xE000ED00)
    record(cpuid_hex=hex(cpuid))
    tp.expect_equal(actual=cpuid >> 24, expected=0x41, description="Arm実装者コード")
