/* A lit lamp_target that is initialized again must go OFF first, even when the new
 * configuration is refused. The upstream host tests do not observe this path. */
#include <stdio.h>
#include "board_l_proposal.h"

static unsigned off_calls;
static uint32_t ccr;
static void force_off(void) { off_calls++; ccr = 0u; }
static void pwm_init_zero(uint32_t period) { (void)period; ccr = 0u; }
static void write_ccr(uint32_t value) { ccr = value; }

int main(void)
{
    static const struct ctrl_port port = {force_off, pwm_init_zero, write_ccr};
    struct lamp_target t = {0};
    const struct board_l_config good = board_l_proposed_config(CTRL_FULL_CCR);
    struct lamp_app_io io;
    unsigned before;
    int failures = 0;

    if (!lamp_target_bind(&t, &port, NULL))
        failures++;
    io = lamp_target_io(&t);
    if (io.initialize_off(io.context, &good) != BOARD_L_OK || io.apply_command(io.context, LAMP_FULL) != BOARD_L_OK ||
        ccr != CTRL_FULL_CCR)
        failures++;                      /* the lamp must really be lit first */
    before = off_calls;
    if (io.initialize_off(io.context, NULL) == BOARD_L_OK || off_calls == before || ccr != 0u)
        failures++;                      /* refused configuration, output OFF */
    if (io.apply_command(io.context, LAMP_FULL) == BOARD_L_OK || ccr != 0u)
        failures++;                      /* and it stays OFF */
    printf("%s: re-initialization forces OFF\n", failures ? "FAIL" : "PASS");
    return failures != 0;
}
