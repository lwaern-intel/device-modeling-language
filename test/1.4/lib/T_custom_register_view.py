# © 2026 Intel Corporation
# SPDX-License-Identifier: MPL-2.0

import simics
from stest import expect_equal, expect_log

t_dev = simics.transaction_t(initiator=obj)
t_other = simics.transaction_t(initiator=conf.sim)
t_read = simics.transaction_t(read=True, size=1)
t_write = simics.transaction_t(write=True, data=b'\0')

# Layouts are constructed lazily if needed before objects_finalized
expect_equal(obj.early_num_regs_attr, 2)

# --- custom_register_view ---
b = obj.bank.single
rv = b.iface.register_view
via = b.iface.register_view_via_transaction

exp_info = [
    ['reg0', 'Register 0', 4, 0, [], False],
    ['reg1', '', 8, 4,
     [['enable', 'Single-bit enable flag', 0, 0],
      ['mode', '', 4, 7],
      ['data', 'Wide data field in upper half', 32, 63]],
     False],
    ['hole', '', 4, 0x1000, [], False],
    ['ctrl', 'Control', 4, 0x400,
     [['en', 'Enable', 0, 0], ['mode', '', 4, 7]], False],
    ['status', '', 2, 0x404, [['ready', '', 0, 0]], False],
    ['arr[0]', '', 1, 0x408, [], False],
    ['arr[1]', '', 1, 0x409, [], False],
    ['alias', 'Aliased', 4, 0x500, [['a', '', 0, 7]], False],
    ['secret', '', 4, 0x10, [], False],
]
exp_names = [info[0] for info in exp_info]
exp_offsets = [info[3] for info in exp_info]
(REG0, REG1, HOLE, CTRL, STATUS, ARR0, ARR1, ALIAS, SECRET) = range(
    len(exp_info))

expect_equal(rv.description(), 'single-layout bank')
expect_equal(rv.number_of_registers(), len(exp_info))
expect_equal([rv.register_info(i) for i in range(len(exp_info))], exp_info)
expect_equal(rv.register_info(len(exp_info)), None)
expect_equal(b.iface.register_view_catalog.register_names(), exp_names)
expect_equal(b.iface.register_view_catalog.register_offsets(), exp_offsets)
# 'status' is a read_only DML register; 'secret' is not writable for t=NULL
expect_equal([b.iface.register_view_read_only.is_read_only(i)
              for i in range(len(exp_info))],
             [i in {STATUS, SECRET} for i in range(len(exp_info))])

# Values of registers not associated with DML registers are accessed through
# the bank's get/set
rv.set_register_value(REG0, 0x11223344)
expect_equal(b.block[0], 0x11223344)
rv.set_register_value(REG1, 0x0102030405060708)
expect_equal(b.block[1:3], [0x05060708, 0x01020304])
expect_equal(rv.get_register_value(REG1), 0x0102030405060708)
rv.set_register_value(HOLE, 5)
expect_equal(rv.get_register_value(HOLE), 0)
expect_equal(rv.get_register_value(SECRET), 0)

# Values of registers associated with DML registers are accessed through
# the DML register, even if the definition was customized
rv.set_register_value(CTRL, 0xf1)
expect_equal(b.ctrl, 0xf1)
rv.set_register_value(ARR1, 0x7)
expect_equal(b.arr, [0, 7])
rv.set_register_value(ALIAS, 0xab)
expect_equal(b.renamed, 0xab)
b.renamed = 0xcd
expect_equal(rv.get_register_value(ALIAS), 0xcd)

# A custom_register_view bank has a single layout
single_lid = via.layout_id(None)
expect_equal(via.layout_id(t_dev), single_lid)
expect_equal(via.layout_id(t_other), single_lid)
expect_equal(via.number_of_registers(single_lid), len(exp_info))
expect_equal(via.register_names(single_lid), exp_names)
expect_equal(via.register_offsets(single_lid), exp_offsets)
expect_equal([via.register_info(single_lid, i) for i in range(len(exp_info))],
             exp_info)
expect_equal(via.register_info(single_lid, len(exp_info)), None)
via.set_register_value(single_lid, REG0, 5)
expect_equal((b.block[0], via.get_register_value(single_lid, REG0)), (5, 5))

def accessibility(reg, t):
    return (via.get_register_presence(single_lid, reg, t),
            via.get_register_readable_bits(single_lid, reg, t),
            via.get_register_writable_bits(single_lid, reg, t))

# Reported bits are restricted to the register's fields, or its size if it
# has no fields
full4 = (0xffffffff, 0xffffffff, 0xffffffff)
for t in (None, t_dev, t_other):
    expect_equal(accessibility(REG0, t), full4)
    expect_equal(accessibility(REG1, t),
                 (0xffffffff000000f1, 0xffffffff000000f1, 0xffffffff000000f1))
    expect_equal(accessibility(STATUS, t), (1, 1, 0))
    expect_equal(accessibility(ARR0, t), (0xff, 0xff, 0xff))
expect_equal(accessibility(CTRL, None), (0xf1, 0xf1, 0xf1))
expect_equal(accessibility(CTRL, t_dev), (0xf1, 0xf1, 0xf1))
expect_equal(accessibility(CTRL, t_other), (0xf1, 0xf0, 0x01))
# By default, a register's present bits is the bitwise OR of its accessible
# bits
expect_equal(accessibility(SECRET, None), (0, 0, 0))
expect_equal(accessibility(SECRET, t_other), (0, 0, 0))
expect_equal(accessibility(SECRET, t_dev), full4)
# register_view_reg_presence can be overridden independently
expect_equal(accessibility(ARR1, t_read), (0xff, 0xff, 0xff))
expect_equal(accessibility(ARR1, t_write), (0, 0xff, 0xff))

# --- custom_register_view_with_layouts ---
m = obj.bank.multi
mrv = m.iface.register_view
mcat = m.iface.register_view_catalog
mvia = m.iface.register_view_via_transaction
m.r = [1, 2, 3, 4]

exp_layouts = [
    # (names, offsets, values)
    (['r[0]', 'a_only'], [0, 4], [1, 2]),
    (['b0'], [8], [0xb000 + 3]),
    (['b1'], [12], [0xb001 + 4]),
    (['r[3]'], [12], [4]),
]

# The layout reported by register_view and register_view_layout(NULL)
# changes dynamically
ids = []
for (mode, (names, offsets, values)) in enumerate(exp_layouts):
    m.mode = mode
    ids.append(mvia.layout_id(None))
    expect_equal(mvia.layout_id(t_other), ids[-1])
    expect_equal(mrv.number_of_registers(), len(names))
    expect_equal(mcat.register_names(), names)
    expect_equal(mcat.register_offsets(), offsets)
    expect_equal([mrv.get_register_value(i) for i in range(len(names))],
                 values)
    expect_equal(mrv.register_info(0)[5], True)
expect_equal(len(set(ids)), len(ids))
# Accesses by the device always use lay_b[1]
for mode in range(len(exp_layouts)):
    m.mode = mode
    expect_equal(mvia.layout_id(t_dev), ids[2])

# Every layout is accessible through register_view_via_transaction,
# regardless of which one is currently in effect
m.mode = 0
for (mlid, (names, offsets, values)) in zip(ids, exp_layouts):
    expect_equal(mvia.number_of_registers(mlid), len(names))
    expect_equal(mvia.register_names(mlid), names)
    expect_equal(mvia.register_offsets(mlid), offsets)
    expect_equal([mvia.get_register_value(mlid, i)
                  for i in range(len(names))], values)
expect_equal(mvia.register_info(ids[0], 1),
             ['a_only', 'Only in lay_a', 4, 4, [], True])
expect_equal(mvia.register_info(ids[3], 0), ['r[3]', '', 4, 12, [], True])

# Default set_register_value, in a layout of the bank and in one declared
# outside it
mvia.set_register_value(ids[0], 1, 0x99)
mvia.set_register_value(ids[3], 0, 0x77)
expect_equal(m.r, [1, 0x99, 3, 0x77])

# Invalid layout IDs, including that of another bank's layout
for bad in (single_lid, 0xdeadbeef00000000):
    for (method, args, ret) in [
            (mvia.number_of_registers, [], 0),
            (mvia.register_names, [], None),
            (mvia.register_offsets, [], None),
            (mvia.register_info, [0], None),
            (mvia.get_register_presence, [0, None], 0),
            (mvia.get_register_readable_bits, [0, None], 0),
            (mvia.get_register_writable_bits, [0, None], 0),
            (mvia.get_register_value, [0], 0),
            (mvia.set_register_value, [0, 1], None)]:
        expect_equal(expect_log(method, [bad] + args, log_type='spec-viol'),
                     ret)
expect_equal(m.r, [1, 0x99, 3, 0x77])
expect_log(via.number_of_registers, [ids[0]], log_type='spec-viol')

# Each layout is constructed exactly once
expect_equal(obj.calc_counts, [1] * 5)

# --- model_regs ---
# Each bank gets a 'model_regs' subobject reporting the bank's DML registers,
# regardless of customization, and forwarding accesses to the bank
model_regs_names = ['arr[0]', 'arr[1]', 'block[0]', 'block[1]', 'block[2]',
                    'block[3]', 'ctrl', 'renamed', 'status']
mr = b.model_regs
mrcat = mr.iface.register_view_catalog
expect_equal(mrcat.register_names(), model_regs_names)
expect_equal(mrcat.register_offsets(),
             [0x408, 0x409, 0, 4, 8, 12, 0x400, 0x40c, 0x404])
expect_equal(mr.iface.register_view.number_of_registers(),
             len(model_regs_names))
ctrl_mr = model_regs_names.index('ctrl')
expect_equal(mr.iface.register_view.register_info(ctrl_mr),
             ['ctrl', 'Control', 4, 0x400,
              [['en', 'Enable', 0, 0], ['mode', '', 4, 7]], False])
mr.iface.register_view.set_register_value(ctrl_mr, 0x10)
expect_equal(b.ctrl, 0x10)
expect_equal([mr.iface.register_view_read_only.is_read_only(i)
              for i in range(len(model_regs_names))],
             [n == 'status' for n in model_regs_names])
expect_equal(m.model_regs.iface.register_view_catalog.register_names(),
             ['r[0]', 'r[1]', 'r[2]', 'r[3]'])

# Accesses to model_regs reach the bank, both io_memory and transaction based
space = simics.SIM_create_object('memory-space', 'space', map=[
    [0, mr, 0, 0, 0x1000],
    [0x1000, obj.bank.tbank[1].model_regs, 0, 0, 0x10]])
b.ctrl = 0x12345678
expect_equal(space.iface.memory_space.read(None, 0x400, 4, 0),
             (0x78, 0x56, 0x34, 0x12))
obj.bank.tbank[1].r = 0xaabbccdd
expect_equal(space.iface.memory_space.read(None, 0x1004, 4, 0),
             (0xdd, 0xcc, 0xbb, 0xaa))
for (i, tb) in enumerate(obj.bank.tbank):
    expect_equal(tb.iface.register_view.number_of_registers(), 0)
    expect_equal(tb.model_regs.iface.register_view_catalog.register_names(),
                 ['r'])
    tb.model_regs.iface.register_view.set_register_value(0, 0x100 + i)
expect_equal([tb.r for tb in obj.bank.tbank], [0x100, 0x101])

# --- register_view_access ---
acc = obj.bank.acc
acc_layout = acc.iface.register_view_via_transaction.layout_id(None)
multi_layout = (
    obj.bank.multi.iface.register_view_via_transaction.layout_id(None))

def access(**atoms):
    t = simics.transaction_t(read=True, size=4, **atoms)
    expect_equal(acc.iface.transaction.issue(t, 0), simics.Sim_PE_No_Exception)
    return obj.access_result

expect_equal(access(), [False, True, 0])
expect_equal(access(register_view_layout=acc_layout,
                    register_view_register=1), [True, True, 1])
# The atoms are found in transactions that this one is chained to
t_prev = simics.transaction_t(register_view_layout=acc_layout,
                              register_view_register=0)
t_chained = simics.transaction_t(read=True, size=4, prev=t_prev)
acc.iface.transaction.issue(t_chained, 0)
expect_equal(obj.access_result, [True, True, 0])

# Mismatching or incomplete atoms are modeler errors
for atoms in [dict(register_view_layout=multi_layout,
                   register_view_register=0),
              dict(register_view_layout=acc_layout,
                   register_view_register=2),
              dict(register_view_layout=acc_layout),
              dict(register_view_register=0)]:
    expect_equal(expect_log(lambda: access(**atoms), log_type='error'),
                 [False, True, 0])
