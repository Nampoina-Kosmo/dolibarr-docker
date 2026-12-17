<?php
/* Copyright (C) 2026 Signarama
 *
 * This program is free software; you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation; either version 3 of the License, or
 * (at your option) any later version.
 */

include_once DOL_DOCUMENT_ROOT.'/core/modules/DolibarrModules.class.php';

/**
 * Module Kardinal Tiers : déploie et maintient les attributs supplémentaires (extrafields)
 * propres à Kardinal sur les tiers (objet natif "societe").
 *
 * Pour ajouter ou modifier un champ sur toutes les instances :
 *   1. modifier le tableau de getManagedExtraFields() ci-dessous ;
 *   2. incrémenter $this->version ;
 *   3. sur chaque instance : désactiver puis réactiver le module.
 * La réactivation crée les champs absents et remet les champs existants à la définition du tableau.
 */
class modKardinalTiers extends DolibarrModules
{
	/**
	 * @param DoliDB $db Database handler
	 */
	public function __construct($db)
	{
		$this->db = $db;

		$this->numero = 500100;
		$this->rights_class = 'kardinaltiers';
		$this->family = 'crm';
		$this->name = preg_replace('/^mod/i', '', get_class($this));
		$this->description = 'Attributs supplémentaires Kardinal sur les tiers';
		$this->version = '1.0.1';
		$this->const_name = 'MAIN_MODULE_'.strtoupper($this->name);
		$this->special = 0;
		$this->picto = 'company';

		$this->module_parts = array();
		$this->dirs = array();
		$this->config_page_url = array('setup.php@kardinaltiers');

		$this->hidden = false;
		$this->depends = array('modSociete');
		$this->requiredby = array();
		$this->conflictwith = array();
		$this->phpmin = array(7, 4);
		$this->need_dolibarr_version = array(16, 0);
		$this->langfiles = array('kardinaltiers@kardinaltiers');

		$this->const = array();
		$this->tabs = array();
		$this->dictionaries = array();
		$this->boxes = array();
		$this->rights = array();
		$this->menu = array();
	}

	/**
	 * Définition des attributs supplémentaires gérés par le module.
	 * C'est la seule source de vérité : init() l'applique, la page de configuration l'affiche.
	 *
	 * Clés de chaque champ :
	 *   code           Code technique (colonne SQL) : minuscules, chiffres et "_", ne jamais le changer ensuite
	 *   label          Libellé affiché
	 *   elementtype    Objet cible ('societe' = tiers)
	 *   type           Type Dolibarr : boolean, varchar, int, double, date, select, sellist, text...
	 *   size           Taille (ex. '255' pour un varchar, '' pour un boolean)
	 *   pos            Position d'affichage
	 *   unique         1 = valeur unique
	 *   required       1 = obligatoire (attention : un boolean obligatoire doit être coché pour enregistrer)
	 *   default        Valeur par défaut
	 *   param          Options (ex. pour un select : array('options' => array('A' => 'Choix A')))
	 *   alwayseditable 1 = modifiable quel que soit l'état de l'objet
	 *   list           Visibilité : 1 = partout, 0 = cachée, 2 = liste seule, 3 = fiche seule, 4/5 = voir doc Dolibarr
	 *   printable      1 = affiché sur les PDF
	 *
	 * @return array<int,array<string,mixed>>
	 */
	public static function getManagedExtraFields()
	{
		return array(
			// v1.0.0 : le tiers fait partie du réseau
			// v1.0.1 : code intra_reseaux -> intra_reseau, libellé « Intra-réseau (sans redevance) »
			array(
				'code'           => 'intra_reseau',
				'label'          => 'Intra-réseau (sans redevance)',
				'elementtype'    => 'societe',
				'type'           => 'boolean',
				'size'           => '',
				'pos'            => 100,
				'unique'         => 0,
				'required'       => 0,
				'default'        => '0',
				'param'          => '',
				'alwayseditable' => 1,
				'list'           => '1',
				'printable'      => 0,
			),

			// Exemple pour un prochain champ (copier le bloc, adapter, incrémenter $this->version) :
			// array(
			// 	'code'           => 'code_reseau',
			// 	'label'          => 'Code réseau',
			// 	'elementtype'    => 'societe',
			// 	'type'           => 'varchar',
			// 	'size'           => '32',
			// 	'pos'            => 110,
			// 	'unique'         => 0,
			// 	'required'       => 0,
			// 	'default'        => '',
			// 	'param'          => '',
			// 	'alwayseditable' => 1,
			// 	'list'           => '1',
			// 	'printable'      => 0,
			// ),
		);
	}

	/**
	 * Activation du module : crée les attributs absents et met à jour ceux qui existent déjà.
	 * Peut être relancé sans risque (désactiver / réactiver le module) : aucune donnée n'est supprimée.
	 *
	 * @param  string $options Options when enabling module ('', 'noboxes')
	 * @return int             1 if OK, 0 if KO
	 */
	public function init($options = '')
	{
		if ($this->syncExtraFields() < 0) {
			return 0;
		}

		return $this->_init(array(), $options);
	}

	/**
	 * Désactivation du module. Les attributs supplémentaires et leurs valeurs sont volontairement
	 * conservés : ils restent visibles sur les tiers et sont réutilisés à la réactivation.
	 *
	 * @param  string $options Options when disabling module ('', 'noboxes')
	 * @return int             1 if OK, 0 if KO
	 */
	public function remove($options = '')
	{
		return $this->_remove(array(), $options);
	}

	/**
	 * Applique getManagedExtraFields() à la base.
	 *  - champ absent  : addExtraField() crée la colonne et sa déclaration ;
	 *  - champ présent : update() remet la déclaration (libellé, position, visibilité...) à la définition du code.
	 *    Une modification faite à la main dans Configuration > Tiers > Attributs supplémentaires est donc écrasée.
	 *
	 * @return int 1 if OK, -1 if KO (message in $this->error)
	 */
	private function syncExtraFields()
	{
		global $langs;

		require_once DOL_DOCUMENT_ROOT.'/core/class/extrafields.class.php';

		$langfile = 'kardinaltiers@kardinaltiers';
		$errors = array();

		foreach (self::getManagedExtraFields() as $f) {
			$extrafields = new ExtraFields($this->db);
			$extrafields->fetch_name_optionals_label($f['elementtype'], true);
			$exists = !empty($extrafields->attributes[$f['elementtype']]['type'][$f['code']]);

			if ($exists) {
				$result = $extrafields->update(
					$f['code'], $f['label'], $f['type'], $f['size'], $f['elementtype'],
					$f['unique'], $f['required'], $f['pos'], $f['param'], $f['alwayseditable'],
					'', $f['list'], '', $f['default'], '', '', $langfile, '1', 0, $f['printable']
				);
			} else {
				$result = $extrafields->addExtraField(
					$f['code'], $f['label'], $f['type'], $f['pos'], $f['size'], $f['elementtype'],
					$f['unique'], $f['required'], $f['default'], $f['param'], $f['alwayseditable'],
					'', $f['list'], '', '', '', $langfile, '1', 0, $f['printable']
				);
			}

			if ($result <= 0) {
				$errors[] = $f['elementtype'].'.'.$f['code'].' : '.($extrafields->error ? $extrafields->error : $this->db->lasterror());
			}
		}

		if ($errors) {
			$langs->load('kardinaltiers@kardinaltiers');
			$this->error = $langs->trans('KardinalTiersErrorSync').' '.implode(' ; ', $errors);
			dol_syslog(__METHOD__.' '.$this->error, LOG_ERR);
			return -1;
		}

		return 1;
	}
}
