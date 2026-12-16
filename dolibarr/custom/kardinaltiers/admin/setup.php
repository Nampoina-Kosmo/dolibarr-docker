<?php
/* Copyright (C) 2026 Signarama
 *
 * This program is free software; you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation; either version 3 of the License, or
 * (at your option) any later version.
 */

$res = 0;
if (!$res && file_exists('../../../main.inc.php')) {
	$res = @include '../../../main.inc.php';
}
if (!$res && file_exists('../../main.inc.php')) {
	$res = @include '../../main.inc.php';
}
if (!$res) {
	die('Include of main fails');
}

require_once DOL_DOCUMENT_ROOT.'/core/lib/admin.lib.php';
require_once DOL_DOCUMENT_ROOT.'/core/class/extrafields.class.php';
dol_include_once('/kardinaltiers/core/modules/modKardinalTiers.class.php');

$langs->loadLangs(array('admin', 'companies', 'kardinaltiers@kardinaltiers'));

if (!$user->admin) {
	accessforbidden();
}

$fields = modKardinalTiers::getManagedExtraFields();

// Déclarations actuellement en base, par objet
$extrafields = new ExtraFields($db);
$loaded = array();
foreach ($fields as $f) {
	if (!isset($loaded[$f['elementtype']])) {
		$extrafields->fetch_name_optionals_label($f['elementtype'], true);
		$loaded[$f['elementtype']] = true;
	}
}

/*
 * View
 */

llxHeader('', $langs->trans('KardinalTiersSetup'));

$linkback = '<a href="'.DOL_URL_ROOT.'/admin/modules.php?restore_lastsearch_values=1">'.$langs->trans('BackToModuleList').'</a>';
print load_fiche_titre($langs->trans('KardinalTiersSetup'), $linkback, 'title_setup');

print info_admin($langs->trans('KardinalTiersActive').'<br>'.$langs->trans('KardinalTiersHowToUpdate'), 0, 0, 'info');
print '<br>';

print load_fiche_titre($langs->trans('KardinalTiersFields'), '', '');

print '<div class="div-table-responsive-no-min">';
print '<table class="noborder centpercent">';
print '<tr class="liste_titre">';
print '<td>'.$langs->trans('KardinalTiersCode').'</td>';
print '<td>'.$langs->trans('Label').'</td>';
print '<td>'.$langs->trans('KardinalTiersObject').'</td>';
print '<td>'.$langs->trans('Type').'</td>';
print '<td class="center">'.$langs->trans('KardinalTiersPosition').'</td>';
print '<td class="center">'.$langs->trans('KardinalTiersRequired').'</td>';
print '<td class="center">'.$langs->trans('KardinalTiersVisibility').'</td>';
print '<td class="center">'.$langs->trans('KardinalTiersPrintable').'</td>';
print '<td>'.$langs->trans('KardinalTiersState').'</td>';
print '</tr>';

foreach ($fields as $f) {
	$attr = isset($extrafields->attributes[$f['elementtype']]) ? $extrafields->attributes[$f['elementtype']] : array();

	if (empty($attr['type'][$f['code']])) {
		$state = img_picto('', 'warning', 'class="pictofixedwidth"').$langs->trans('KardinalTiersStateMissing');
	} elseif ($attr['label'][$f['code']] != $f['label']
		|| $attr['type'][$f['code']] != $f['type']
		|| (int) $attr['pos'][$f['code']] != (int) $f['pos']
		|| (int) $attr['required'][$f['code']] != (int) $f['required']
		|| (string) $attr['list'][$f['code']] != (string) $f['list']
		|| (int) $attr['printable'][$f['code']] != (int) $f['printable']) {
		$state = img_picto('', 'warning', 'class="pictofixedwidth"').$langs->trans('KardinalTiersStateDifferent');
	} else {
		$state = img_picto('', 'tick', 'class="pictofixedwidth"').$langs->trans('KardinalTiersStateOk');
	}

	print '<tr class="oddeven">';
	print '<td><span class="opacitymedium">options_</span>'.dol_escape_htmltag($f['code']).'</td>';
	print '<td>'.dol_escape_htmltag($f['label']).'</td>';
	print '<td>'.dol_escape_htmltag($f['elementtype']).'</td>';
	print '<td>'.dol_escape_htmltag($f['type']).'</td>';
	print '<td class="center">'.((int) $f['pos']).'</td>';
	print '<td class="center">'.yn($f['required']).'</td>';
	print '<td class="center">'.dol_escape_htmltag($f['list']).'</td>';
	print '<td class="center">'.yn($f['printable']).'</td>';
	print '<td>'.$state.'</td>';
	print '</tr>';
}

print '</table>';
print '</div>';

llxFooter();
$db->close();
