from pprint import pformat
import dev_util
from stest import expect_equal

b = obj.bank.single_layout
# regs = dev_util.bank_regs(b)

b_regs = [b.iface.register_view.register_info(i)
          for i in range(b.iface.register_view.number_of_registers())]

expect_equal(
    b_regs,
    [['reg0', 'Register 0', 4, 0, [], False],
     ['reg1', '', 8, 4,
      [['enable', 'Single-bit enable flag', 0, 0],
       ['mode', '', 4, 7],
       ['data', 'Wide data field in upper half', 32, 63]],
      False]])

